import json
import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.genie_agent import build_genie_runner, get_fallback_session_service, get_session_service
from app.api.dependencies import get_bearer_token, get_current_user
from app.core.database import get_db, get_session_factory
from app.core.exceptions import AppError
from app.guardrails.input_gateway import validate_user_input
from app.guardrails.output_validator import PostGenerationOutputGuard, SAFE_FALLBACK_MESSAGE
from app.models.conversation import ConversationMessage, ConversationThread
from app.models.user import User
from app.services.context_service import format_user_context_for_prompt
from app.services.food_cards import extract_food_card_group
from app.services.memory_service import extract_and_save_memories, format_memories_for_prompt

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/threads", tags=["threads"])


class CreateThreadRequest(BaseModel):
    title: str = "New Chat"


class UpdateThreadRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    is_archived: bool | None = None


class SendMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    tool_mode: Literal["native", "mcp"] = "native"


def _serialize_thread(t: ConversationThread) -> dict:
    return {
        "id": str(t.id),
        "title": t.title,
        "adk_session_id": t.adk_session_id,
        "is_archived": t.is_archived,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


def _get_owned_thread(db: Session, user_id: uuid.UUID, thread_id: uuid.UUID) -> ConversationThread:
    thread = db.get(ConversationThread, thread_id)
    if not thread:
        raise AppError(status_code=404, code="THREAD_NOT_FOUND", message="Conversation thread not found.")
    if thread.user_id != user_id:
        raise AppError(status_code=403, code="FORBIDDEN", message="Cannot access another user's thread.")
    return thread


@router.post("")
def create_thread(
    payload: CreateThreadRequest = CreateThreadRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    thread_id = uuid.uuid4()
    thread = ConversationThread(
        id=thread_id,
        user_id=current_user.id,
        title=payload.title.strip() or "New Chat",
        adk_session_id=str(thread_id),
    )
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return _serialize_thread(thread)


@router.get("")
def list_threads(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(ConversationThread)
        .where(ConversationThread.user_id == current_user.id, ConversationThread.is_archived.is_(False))
        .order_by(ConversationThread.updated_at.desc())
    ).all()
    return [_serialize_thread(r) for r in rows]


@router.get("/{thread_id}")
def get_thread(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return _serialize_thread(_get_owned_thread(db, current_user.id, thread_id))


@router.patch("/{thread_id}")
def update_thread(
    thread_id: uuid.UUID,
    payload: UpdateThreadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    thread = _get_owned_thread(db, current_user.id, thread_id)
    if payload.title is not None:
        thread.title = payload.title.strip()
    if payload.is_archived is not None:
        thread.is_archived = payload.is_archived
    db.commit()
    db.refresh(thread)
    return _serialize_thread(thread)


@router.delete("/{thread_id}")
async def delete_thread(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    thread = _get_owned_thread(db, current_user.id, thread_id)
    adk_session_id = thread.adk_session_id
    db.delete(thread)
    db.commit()
    try:
        await get_session_service().delete_session(
            app_name="twiggy_genie", user_id=str(current_user.id), session_id=adk_session_id
        )
    except Exception:
        pass
    return {"status": "deleted", "thread_id": str(thread_id)}


@router.get("/{thread_id}/messages")
def list_messages(
    thread_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    _get_owned_thread(db, current_user.id, thread_id)
    rows = db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.thread_id == thread_id)
        .order_by(ConversationMessage.created_at.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        {
            "id": str(m.id),
            "role": m.role,
            "content": m.content,
            "metadata": m.meta or {},
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/{thread_id}/messages")
async def send_thread_message(
    thread_id: uuid.UUID,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    token: str = Depends(get_bearer_token),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    thread = _get_owned_thread(db, current_user.id, thread_id)
    user_id = str(current_user.id)
    adk_session_id = thread.adk_session_id

    guard = validate_user_input(payload.message, user_id=user_id)
    if not guard.allowed:
        raise AppError(status_code=400, code=guard.category.upper(), message=guard.reason or "Blocked by input guardrail.")
    clean_message = guard.sanitized_input

    # Persist user message immediately
    user_msg = ConversationMessage(
        thread_id=thread.id,
        user_id=current_user.id,
        role="user",
        content=clean_message,
        meta={},
    )
    db.add(user_msg)
    if thread.title == "New Chat":
        thread.title = clean_message[:50]
    thread.updated_at = datetime.now(timezone.utc)
    db.commit()

    extract_and_save_memories(db, current_user.id, clean_message, thread.id)
    memory_context = format_user_context_for_prompt(current_user) + format_memories_for_prompt(db, current_user.id)
    recent_msgs = db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.thread_id == thread.id)
        .order_by(ConversationMessage.created_at.desc())
        .limit(10)
    ).all()
    if len(recent_msgs) > 1:
        history_lines = [f"{m.role}: {m.content}" for m in reversed(recent_msgs[1:])]
        memory_context += "\n\nRecent Thread History:\n" + "\n".join(history_lines)

    session_service = get_session_service()
    try:
        existing = await session_service.get_session(
            app_name="twiggy_genie", user_id=user_id, session_id=adk_session_id
        )
        if not existing:
            await session_service.create_session(
                app_name="twiggy_genie", user_id=user_id, session_id=adk_session_id
            )
    except Exception as exc:
        logger.warning(
            "ADK DatabaseSessionService failed (%s); falling back to InMemorySessionService",
            type(exc).__name__,
        )
        session_service = get_fallback_session_service()
        existing = await session_service.get_session(
            app_name="twiggy_genie", user_id=user_id, session_id=adk_session_id
        )
        if not existing:
            await session_service.create_session(
                app_name="twiggy_genie", user_id=user_id, session_id=adk_session_id
            )

    runner, toolset = build_genie_runner(
        current_user.id,
        memory_context=memory_context,
        tool_mode=payload.tool_mode,
        bearer_token=token,
        session_service=session_service,
    )

    async def event_stream() -> AsyncGenerator[str, None]:
        yield _sse("status", {"status": "thinking", "thread_id": str(thread_id), "title": thread.title, "tool_mode": payload.tool_mode})
        final_text = ""
        tools_used: list[str] = []
        structured_cards: list[dict] = []
        try:
            content = types.Content(role="user", parts=[types.Part.from_text(text=clean_message)])
            async for event in runner.run_async(
                user_id=user_id,
                session_id=adk_session_id,
                new_message=content,
                run_config=RunConfig(max_llm_calls=12, streaming_mode=StreamingMode.SSE),
            ):
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if part.function_call:
                            tools_used.append(part.function_call.name)
                            yield _sse("tool_started", {"tool": part.function_call.name})
                        elif part.function_response:
                            yield _sse("tool_completed", {"tool": part.function_response.name})
                            card_group = extract_food_card_group(
                                part.function_response.name,
                                part.function_response.response,
                            )
                            if card_group is not None:
                                idx_existing = next(
                                    (i for i, c in enumerate(structured_cards) if c.get("kind") == card_group["kind"]),
                                    None,
                                )
                                if idx_existing is not None:
                                    structured_cards[idx_existing] = card_group
                                else:
                                    structured_cards.append(card_group)
                                yield _sse("food_items", card_group)
                        elif part.text:
                            if not getattr(event, "partial", True) and final_text:
                                continue
                            guard_out = PostGenerationOutputGuard.validate(part.text)
                            if guard_out.decision == "BLOCK":
                                final_text = SAFE_FALLBACK_MESSAGE
                                yield _sse("text", {"delta": SAFE_FALLBACK_MESSAGE})
                                break
                            final_text += guard_out.sanitized_text
                            yield _sse("text", {"delta": guard_out.sanitized_text})

            final_guard = PostGenerationOutputGuard.validate(final_text)
            final_text = final_guard.sanitized_text

            # Persist assistant message
            msg_meta: dict = {"tools": list(dict.fromkeys(tools_used)), "tool_mode": payload.tool_mode}
            if structured_cards:
                msg_meta["structured_cards"] = structured_cards
                msg_meta["food_cards"] = structured_cards[-1]
            SessionLocal = get_session_factory()
            with SessionLocal() as write_db:
                write_db.add(
                    ConversationMessage(
                        thread_id=thread_id,
                        user_id=current_user.id,
                        role="assistant",
                        content=final_text,
                        meta=msg_meta,
                    )
                )
                t_row = write_db.get(ConversationThread, thread_id)
                if t_row:
                    t_row.updated_at = datetime.now(timezone.utc)
                write_db.commit()

            yield _sse("done", {"thread_id": str(thread_id), "text": final_text})
        except Exception as exc:
            yield _sse("error", {"code": "AGENT_ERROR", "message": f"Genie encountered an error: {type(exc).__name__}"})
        finally:
            try:
                if toolset is not None:
                    await toolset.close()
            except Exception:
                pass

    return StreamingResponse(event_stream(), media_type="text/event-stream")
