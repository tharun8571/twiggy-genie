import json
import uuid
from collections.abc import AsyncGenerator
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.genai import types
from pydantic import BaseModel, Field

from app.agent.genie_agent import build_genie_runner, get_session_service
from app.api.dependencies import get_bearer_token, get_current_user
from app.core.exceptions import AppError
from app.guardrails.input_gateway import validate_user_input
from app.guardrails.output_validator import redact_sensitive_output
from app.models.user import User

router = APIRouter(prefix="/agent", tags=["agent"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = None
    tool_mode: Literal["native", "mcp"] = "native"


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/chat")
async def chat_with_genie(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    token: str = Depends(get_bearer_token),
) -> StreamingResponse:
    """Stream Genie AI responses and MCP tool activity via Server-Sent Events (SSE)."""
    session_id = payload.session_id or f"session-{uuid.uuid4().hex[:12]}"
    user_id = str(current_user.id)
    guard = validate_user_input(payload.message, user_id=user_id)
    if not guard.allowed:
        raise AppError(status_code=400, code=guard.category.upper(), message=guard.reason or "Blocked by input guardrail.")
    clean_message = guard.sanitized_input
    runner, toolset = build_genie_runner(
        current_user.id,
        tool_mode=payload.tool_mode,
        bearer_token=token,
    )
    session_service = get_session_service()

    existing = await session_service.get_session(
        app_name="twiggy_genie", user_id=user_id, session_id=session_id
    )
    if not existing:
        await session_service.create_session(
            app_name="twiggy_genie", user_id=user_id, session_id=session_id
        )

    async def event_stream() -> AsyncGenerator[str, None]:
        yield _sse("status", {"status": "thinking", "session_id": session_id})
        final_text = ""
        try:
            content = types.Content(
                role="user", parts=[types.Part.from_text(text=clean_message)]
            )
            async for event in runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=content,
                run_config=RunConfig(max_llm_calls=12, streaming_mode=StreamingMode.SSE),
            ):
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if part.function_call:
                            yield _sse(
                                "tool_started",
                                {"tool": part.function_call.name},
                            )
                        elif part.function_response:
                            yield _sse(
                                "tool_completed",
                                {"tool": part.function_response.name},
                            )
                        elif part.text:
                            safe_delta = redact_sensitive_output(part.text)
                            final_text += safe_delta
                            yield _sse("text", {"delta": safe_delta})

            yield _sse("done", {"session_id": session_id, "text": final_text})
        except Exception as exc:
            yield _sse(
                "error",
                {"code": "AGENT_ERROR", "message": f"Genie encountered an error: {type(exc).__name__}"},
            )
        finally:
            try:
                if toolset is not None:
                    await toolset.close()
            except Exception:
                pass

    return StreamingResponse(event_stream(), media_type="text/event-stream")
