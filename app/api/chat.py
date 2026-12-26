"""Chat session and SSE streaming endpoints for Twiggy Genie."""

from collections.abc import AsyncIterator
from datetime import datetime
from uuid import UUID

import httpx2
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, Session, Token
from app.genie.agent import AgentEvent, run_turn_over_mcp
from app.genie.gate import (
    GateState,
    extract_max_total,
    filter_tools_for_turn,
    guard_tool_call,
)
from app.genie.llm import LLMMessage
from app.genie.prompt import build_system_prompt
from app.genie.voice import MAX_AUDIO_BYTES, TranscriptionError, transcribe_audio
from app.models import ChatMessage, ChatSession, Confirmation
from app.services import cart as cart_service
from app.services import orders as order_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatSessionOut(BaseModel):
    id: UUID
    turn_no: int
    clarification_used: bool
    max_total: int | None
    pending_confirmation_id: str | None
    created_at: datetime


class ChatMessageOut(BaseModel):
    id: int
    turn_no: int
    role: str
    content: dict
    created_at: datetime


class SendMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: str | None = Field(default=None, max_length=40)


class TranscribeResponse(BaseModel):
    text: str


@router.post("/transcribe")
async def transcribe_voice(
    request: Request,
    user: CurrentUser,
    audio: UploadFile = File(...),
    language: str | None = Form(default=None),
) -> TranscribeResponse:
    """Transcribe voice input in any language using Gemini (Groq Whisper fallback)."""
    data = await audio.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio clip is too large (max 5 MB).")
    try:
        text = await transcribe_audio(
            request.app.state.settings, data, audio.content_type, language
        )
    except TranscriptionError as exc:
        raise HTTPException(502, f"Voice transcription failed: {exc}") from None
    return TranscribeResponse(text=text)


def _session_out(chat: ChatSession) -> ChatSessionOut:
    return ChatSessionOut(
        id=chat.id,
        turn_no=chat.turn_no,
        clarification_used=chat.clarification_used,
        max_total=chat.max_total,
        pending_confirmation_id=chat.pending_confirmation_id,
        created_at=chat.created_at,
    )


async def _get_owned_session(session: AsyncSession, user_id: UUID, session_id: UUID) -> ChatSession:
    chat = await session.scalar(
        select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
    )
    if chat is None:
        raise HTTPException(404, "Chat session not found")
    return chat


def _summarize_tool_calls(calls: list[dict]) -> str:
    """Compact digest of dish IDs and cart/order results for multi-turn follow-ups."""
    parts: list[str] = []
    for call in calls[-6:]:
        if call.get("is_error"):
            err = call.get("result") or {}
            if isinstance(err, dict) and err.get("code"):
                parts.append(f"{call.get('name')} ERROR {err['code']}")
            continue
        name = call.get("name")
        result = call.get("result")
        if not isinstance(result, dict):
            continue
        if name == "search_restaurants":
            dishes = []
            for rest in (result.get("restaurants") or [])[:4]:
                for dish in (rest.get("matching_dishes") or [])[:3]:
                    dishes.append(f"{dish.get('dish_id')}={dish.get('name')} ₹{dish.get('price')}")
            if dishes:
                parts.append("search: " + ", ".join(dishes[:8]))
        elif name == "get_menu":
            dishes = [
                f"{d.get('dish_id')}={d.get('name')} ₹{d.get('price')}"
                for d in (result.get("dishes") or [])[:8]
            ]
            if dishes:
                parts.append("menu: " + ", ".join(dishes))
        elif name == "add_to_cart":
            cart_info = result.get("cart") or {}
            items = [
                f"{i.get('dish_id')}×{i.get('quantity')}"
                for i in (cart_info.get("items") or [])
            ]
            parts.append("cart: " + (", ".join(items) or "empty"))
        elif name == "preview_order" and result.get("confirmation_id"):
            parts.append(f"preview: {result['confirmation_id']}")
    return " | ".join(parts)


async def _load_history(session: AsyncSession, session_id: UUID, limit: int = 24) -> list[LLMMessage]:
    rows = (
        await session.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
        )
    ).all()
    history: list[LLMMessage] = []
    for row in reversed(rows):
        if row.role == "tool":
            summary = _summarize_tool_calls(row.content.get("calls") or []) if isinstance(row.content, dict) else ""
            if summary:
                history.append(LLMMessage(role="assistant", content=f"[Earlier tool context: {summary}]"))
            continue
        text = row.content.get("text") if isinstance(row.content, dict) else ""
        if text:
            history.append(LLMMessage(role=row.role, content=str(text)))
    return history


@router.get("/sessions")
async def list_sessions(user: CurrentUser, session: Session) -> list[ChatSessionOut]:
    rows = (
        await session.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == user.id)
            .order_by(ChatSession.created_at.desc())
            .limit(20)
        )
    ).all()
    return [_session_out(row) for row in rows]


@router.post("/sessions", status_code=201)
async def create_session(user: CurrentUser, session: Session) -> ChatSessionOut:
    chat = ChatSession(user_id=user.id)
    session.add(chat)
    await session.commit()
    await session.refresh(chat)
    return _session_out(chat)


@router.get("/sessions/{session_id}/messages")
async def list_messages(
    session_id: UUID, user: CurrentUser, session: Session
) -> list[ChatMessageOut]:
    await _get_owned_session(session, user.id, session_id)
    rows = (
        await session.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id.asc())
        )
    ).all()
    return [
        ChatMessageOut(
            id=row.id,
            turn_no=row.turn_no,
            role=row.role,
            content=row.content,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/sessions/{session_id}/messages")
async def send_message(
    session_id: UUID,
    body: SendMessageRequest,
    request: Request,
    user: CurrentUser,
    token: Token,
    session: Session,
) -> StreamingResponse:
    llm = request.app.state.llm
    if llm is None:
        raise HTTPException(
            503,
            "LLM provider is not configured. Set LLM_PRIMARY_PROVIDER, LLM_PRIMARY_MODEL, "
            "and the matching API key.",
        )

    chat = await _get_owned_session(session, user.id, session_id)
    history = await _load_history(session, chat.id)

    chat.turn_no += 1
    current_turn = chat.turn_no
    stated_cap = extract_max_total(body.message)
    if stated_cap is not None:
        chat.max_total = stated_cap
    session.add(
        ChatMessage(
            session_id=chat.id,
            turn_no=current_turn,
            role="user",
            content={"text": body.message},
        )
    )
    await session.commit()

    awaiting_reconfirmation = False
    reconfirmation_id: str | None = None
    if chat.pending_confirmation_id:
        confirmation = await session.scalar(
            select(Confirmation).where(Confirmation.id == chat.pending_confirmation_id)
        )
        if confirmation is not None and confirmation.status == "awaiting_reconfirmation":
            awaiting_reconfirmation = True
            reconfirmation_id = confirmation.reconfirmation_id
        elif confirmation is None or confirmation.status == "used":
            chat.pending_confirmation_id = None
            chat.pending_since_turn = None
            chat.reconfirmation_since_turn = None
            await session.commit()

    gate_state = GateState(
        current_turn=current_turn,
        pending_confirmation_id=chat.pending_confirmation_id,
        pending_since_turn=chat.pending_since_turn,
        awaiting_reconfirmation=awaiting_reconfirmation,
        reconfirmation_since_turn=chat.reconfirmation_since_turn,
        reconfirmation_id=reconfirmation_id,
        max_total=chat.max_total,
    )

    current_cart = await cart_service.view_cart(session, user)
    usual_orders = await order_service.get_usual_orders(session, user, limit=3)

    system_prompt = build_system_prompt(
        user,
        clarification_used=chat.clarification_used,
        max_total=chat.max_total,
        pending_confirmation_id=chat.pending_confirmation_id,
        awaiting_reconfirmation=awaiting_reconfirmation,
        cart_summary=current_cart.model_dump(),
        usual_orders=[u.model_dump() for u in usual_orders],
        preferred_language=body.language,
    )

    sessions_maker = request.app.state.sessions
    transport = httpx2.ASGITransport(request.app)
    mcp_url = "https://twiggy-local/mcp"

    async def stream() -> AsyncIterator[str]:
        trace: list[dict] = []
        final_text: str | None = None
        preview_id: str | None = None
        invalidate_preview = False
        reconfirmed_now = False
        placed_now = False

        try:
            async for event in run_turn_over_mcp(
                llm=llm,
                mcp_url=mcp_url,
                bearer_token=token or "",
                system_prompt=system_prompt,
                history=history,
                user_text=body.message,
                transport=transport,
                filter_tools=lambda tools: filter_tools_for_turn(tools, gate_state, body.message),
                guard_tool=lambda name, args, allowed: guard_tool_call(
                    name, args, allowed, gate_state, body.message
                ),
            ):
                if event.type == "tool_result":
                    trace.append(event.data)
                    tname = event.data.get("name")
                    terr = bool(event.data.get("is_error"))
                    if tname == "add_to_cart" and not terr:
                        invalidate_preview = True
                        preview_id = None
                        reconfirmed_now = False
                    elif tname == "preview_order" and terr:
                        invalidate_preview = True
                        preview_id = None
                        reconfirmed_now = False
                elif event.type == "preview":
                    preview = event.data.get("preview") or {}
                    preview_id = preview.get("confirmation_id")
                    invalidate_preview = False
                elif event.type == "reconfirmation":
                    reconfirmed_now = True
                elif event.type == "order_placed":
                    placed_now = True
                elif event.type == "message":
                    final_text = event.data.get("text")
                yield event.as_sse()
        except Exception as exc:
            yield AgentEvent("error", {"message": f"Chat failed: {exc}"}).as_sse()
            yield AgentEvent("done", {}).as_sse()
            return

        async with sessions_maker() as db_session:
            row = await db_session.scalar(select(ChatSession).where(ChatSession.id == session_id))
            if row is not None:
                if invalidate_preview:
                    row.pending_confirmation_id = None
                    row.pending_since_turn = None
                    row.reconfirmation_since_turn = None
                if preview_id:
                    row.pending_confirmation_id = preview_id
                    row.pending_since_turn = current_turn
                    row.reconfirmation_since_turn = None
                if reconfirmed_now:
                    row.reconfirmation_since_turn = current_turn
                if placed_now:
                    row.pending_confirmation_id = None
                    row.pending_since_turn = None
                    row.reconfirmation_since_turn = None
                    row.max_total = None
                    row.clarification_used = False
                elif final_text and final_text.rstrip().endswith("?") and not preview_id:
                    row.clarification_used = True
                if trace:
                    db_session.add(
                        ChatMessage(
                            session_id=row.id,
                            turn_no=current_turn,
                            role="tool",
                            content={"calls": trace},
                        )
                    )
                if final_text:
                    db_session.add(
                        ChatMessage(
                            session_id=row.id,
                            turn_no=current_turn,
                            role="assistant",
                            content={"text": final_text},
                        )
                    )
                await db_session.commit()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
