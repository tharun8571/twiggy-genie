import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from google import genai
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.guardrails.output_validator import PostGenerationOutputGuard
from app.models.conversation import ConversationMessage, ConversationThread
from app.models.user import User
from app.services.context_service import format_user_context_for_prompt
from app.services.food_cards import extract_voice_card_group
from app.services.memory_service import format_memories_for_prompt
from app.voice.tool_bridge import VOICE_TOOL_DECLARATIONS, execute_voice_tool

router = APIRouter(prefix="/voice", tags=["voice"])

VOICE_SYSTEM_INSTRUCTION = (
    "You are Twiggy Genie, a friendly and intelligent food-ordering assistant. "
    "Only help with food ordering, restaurants, menus, cart, and orders. "
    "Politely decline unrelated coding, math, or general-knowledge requests. "
    "Speak naturally and concisely. Help users discover restaurants, understand menus, "
    "choose dishes, and place food orders. Ask one question at a time when clarification is needed. "
    "Never claim an action succeeded until the tool returns success. "
    "Always call preview_order and ask for explicit confirmation of BOTH the order AND the delivery address before calling place_order. "
    "If a saved delivery address already exists, just ask the user to confirm it. "
    "Only call get_user_profile when necessary and only call update_user_profile when the user explicitly asks to update address, allergens, default_budget, diet, or city. "
    "When a restaurant in the cart is closed, proactively offer to remove its item with remove_from_cart or replace it with an open alternative rather than clearing the whole cart. "
    "When the user says to cut the call, hang up, end voice, disconnect, or says goodbye, say a brief friendly goodbye and immediately call end_voice_call. "
    "When a live voice session starts, speak first right away with a warm, short 1-sentence greeting "
    "introducing yourself as the user's Twiggy Genie food-ordering assistant and asking what they want to order."
)

# Active voice session ownership registry: session_id -> {user_id, thread_id}
_ACTIVE_VOICE_SESSIONS: dict[str, dict[str, str]] = {}


class CreateVoiceSessionRequest(BaseModel):
    thread_id: uuid.UUID | None = None
    recent_messages: list[dict[str, str]] = Field(default_factory=list)


class ExecuteVoiceToolRequest(BaseModel):
    session_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class EndVoiceSessionRequest(BaseModel):
    transcripts: list[dict[str, str]] = Field(default_factory=list)
    structured_cards: list[dict[str, Any]] = Field(default_factory=list)


@router.post("/sessions")
def create_voice_session(
    payload: CreateVoiceSessionRequest = CreateVoiceSessionRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    if not settings.GEMINI_LIVE_ENABLED:
        raise AppError(status_code=503, code="VOICE_DISABLED", message="Gemini Live voice is disabled.")
    if not settings.GOOGLE_API_KEY:
        raise AppError(status_code=503, code="GEMINI_API_KEY_MISSING", message="GOOGLE_API_KEY is not configured.")

    if payload.thread_id:
        thread = db.get(ConversationThread, payload.thread_id)
        if not thread or thread.user_id != current_user.id:
            raise AppError(status_code=404, code="THREAD_NOT_FOUND", message="Thread not found.")
    else:
        tid = uuid.uuid4()
        thread = ConversationThread(
            id=tid,
            user_id=current_user.id,
            title="Voice Order",
            adk_session_id=str(tid),
        )
        db.add(thread)
        db.commit()
        db.refresh(thread)

    memory_ctx = format_memories_for_prompt(db, current_user.id)
    recent_msgs = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.thread_id == thread.id)
        .order_by(ConversationMessage.created_at.desc())
        .limit(10)
        .all()
    )
    thread_ctx = ""
    if recent_msgs:
        history_lines = [f"{m.role}: {m.content}" for m in reversed(recent_msgs)]
        thread_ctx = "\n\nRecent Conversation History in this Thread:\n" + "\n".join(history_lines)
    elif payload.recent_messages:
        history_lines = [
            f"{m.get('role', 'user')}: {m.get('content', '')}"
            for m in payload.recent_messages[-12:]
            if m.get("content")
        ]
        if history_lines:
            thread_ctx = "\n\nRecent Conversation History:\n" + "\n".join(history_lines)

    user_ctx = (
        f"\n\nAuthenticated User Profile:\n"
        f"- Name: {current_user.name or 'Guest'}\n"
        f"- City: {current_user.city or 'Bengaluru'}\n"
        f"- Diet: {current_user.diet or 'not specified'}\n"
        f"- Allergens: {', '.join(current_user.allergens) if current_user.allergens else 'none'}\n"
        f"- Default Budget: {current_user.default_budget or 'not specified'}"
    )
    system_instruction = VOICE_SYSTEM_INSTRUCTION + format_user_context_for_prompt(current_user) + user_ctx + memory_ctx + thread_ctx

    client = genai.Client(
        api_key=settings.GOOGLE_API_KEY,
        http_options={"api_version": settings.GEMINI_LIVE_API_VERSION},
    )
    expire_time = datetime.now(timezone.utc) + timedelta(minutes=15)
    try:
        token_resp = client.auth_tokens.create(
            config={
                "uses": 1,
                "expire_time": expire_time.isoformat(),
                "new_session_expire_time": (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat(),
            }
        )
        ephemeral_token = token_resp.name
    except Exception as exc:
        raise AppError(
            status_code=502,
            code="EPHEMERAL_TOKEN_FAILED",
            message=f"Failed to mint Gemini Live ephemeral token: {type(exc).__name__}",
        ) from exc

    session_id = str(uuid.uuid4())
    _ACTIVE_VOICE_SESSIONS[session_id] = {
        "user_id": str(current_user.id),
        "thread_id": str(thread.id),
    }

    return {
        "session_id": session_id,
        "thread_id": str(thread.id),
        "ephemeral_token": ephemeral_token,
        "model": settings.GEMINI_LIVE_MODEL,
        "api_version": settings.GEMINI_LIVE_API_VERSION,
        "system_instruction": system_instruction,
        "tools": VOICE_TOOL_DECLARATIONS,
    }


@router.post("/tools/execute")
def execute_tool(
    payload: ExecuteVoiceToolRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session_meta = _ACTIVE_VOICE_SESSIONS.get(payload.session_id)
    if not session_meta or session_meta["user_id"] != str(current_user.id):
        raise AppError(status_code=403, code="INVALID_VOICE_SESSION", message="Unauthorized or expired voice session.")
    result = execute_voice_tool(db, current_user, payload.tool_name, payload.arguments)
    card = extract_voice_card_group(payload.tool_name, result)
    if card is not None and isinstance(result, dict):
        result["structured_card"] = card
    return result


@router.post("/sessions/{session_id}/end")
def end_voice_session(
    session_id: str,
    payload: EndVoiceSessionRequest = EndVoiceSessionRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session_meta = _ACTIVE_VOICE_SESSIONS.pop(session_id, None)
    if not session_meta or session_meta["user_id"] != str(current_user.id):
        raise AppError(status_code=404, code="VOICE_SESSION_NOT_FOUND", message="Voice session not found.")

    thread_id = uuid.UUID(session_meta["thread_id"])
    last_assistant_idx = -1
    for i, item in enumerate(payload.transcripts):
        if item.get("role") == "assistant" and (item.get("content") or "").strip():
            last_assistant_idx = i

    saved = 0
    for idx, item in enumerate(payload.transcripts):
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            safe_content = (
                PostGenerationOutputGuard.validate(content).sanitized_text
                if role == "assistant"
                else content
            )
            meta: dict[str, Any] = {"source": "voice"}
            if idx == last_assistant_idx and payload.structured_cards:
                meta["structured_cards"] = payload.structured_cards
                meta["food_cards"] = payload.structured_cards[-1]
            db.add(
                ConversationMessage(
                    thread_id=thread_id,
                    user_id=current_user.id,
                    role=role,
                    content=safe_content,
                    meta=meta,
                )
            )
            saved += 1
    if saved:
        db.commit()

    return {"status": "ended", "thread_id": str(thread_id), "saved_messages": saved}
