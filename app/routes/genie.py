"""Genie AI chat and session routes."""

import asyncio
import json
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.auth import bearer_scheme, get_current_user
from app.config import settings
from app.database import get_db
from app.models import ConversationSession, User
from app.schemas import GenieChatRequest, GenieChatResponse
from app.services import commerce
from app.services.genie import (
    GenieError,
    get_session_history,
    list_user_sessions,
    run_genie_turn,
)

router = APIRouter(prefix="/api/genie", tags=["genie"])


def _resolve_mcp_url(request: Request) -> str:
    if settings.MCP_SERVER_URL and settings.MCP_SERVER_URL.strip():
        return settings.MCP_SERVER_URL.strip()
    # On Render, PORT is set; talk locally inside the container rather than hairpinning via HTTPS proxy
    port = os.getenv("PORT", "").strip()
    if port.isdigit():
        return f"http://127.0.0.1:{port}/mcp"
    return f"{str(request.base_url).rstrip('/')}/mcp"


@router.post("/chat", response_model=GenieChatResponse)
async def genie_chat(
    payload: GenieChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> GenieChatResponse:
    """Send a natural-language message to Genie and receive reply, tool trace, cart, and preview."""
    token = credentials.credentials if credentials else ""
    mcp_url = _resolve_mcp_url(request)
    try:
        result = await run_genie_turn(
            db=db,
            user=current_user,
            bearer_token=token,
            mcp_url=mcp_url,
            user_message=payload.message,
            session_id=payload.session_id,
        )
        return GenieChatResponse(**result)
    except GenieError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/chat/stream")
async def genie_chat_stream(
    payload: GenieChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream live MCP tool-call progress events and final GenieChatResponse as NDJSON."""
    token = credentials.credentials if credentials else ""
    mcp_url = _resolve_mcp_url(request)
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def on_trace_event(entry: dict) -> None:
        await queue.put(json.dumps({"type": "trace", "entry": entry}) + "\n")

    async def run_worker() -> None:
        try:
            result = await run_genie_turn(
                db=db,
                user=current_user,
                bearer_token=token,
                mcp_url=mcp_url,
                user_message=payload.message,
                session_id=payload.session_id,
                on_trace_event=on_trace_event,
            )
            await queue.put(json.dumps({"type": "done", "data": result}) + "\n")
        except GenieError as exc:
            await queue.put(json.dumps({"type": "error", "detail": exc.detail}) + "\n")
        except Exception:
            await queue.put(
                json.dumps({"type": "error", "detail": "Unexpected error while chatting with Genie."}) + "\n"
            )
        finally:
            await queue.put(None)

    async def event_generator():
        task = asyncio.create_task(run_worker())
        try:
            while True:
                line = await queue.get()
                if line is None:
                    break
                yield line
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")


@router.get("/sessions")
def list_genie_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """List conversation sessions owned by the logged-in user."""
    return {"sessions": list_user_sessions(db=db, user=current_user)}


@router.get("/sessions/{session_id}")
def get_genie_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Retrieve conversation history for a session owned by the logged-in user."""
    try:
        return get_session_history(db=db, user=current_user, session_id=session_id)
    except GenieError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/sessions/{session_id}/confirm", response_model=GenieChatResponse)
async def confirm_genie_order(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> GenieChatResponse:
    """Explicitly confirm and place the previewed order for this session."""
    session = (
        db.query(ConversationSession)
        .filter(ConversationSession.id == session_id)
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Conversation session not found")
    if session.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to conversation session")
    if not session.pending_confirmation_id:
        db.expire_all()
        return GenieChatResponse(
            session_id=session.id,
            reply="There is no pending order preview to confirm.",
            tool_trace=[],
            cart=commerce.view_cart(db, current_user),
            order_preview=None,
            requires_confirmation=False,
            requires_high_value_confirmation=False,
        )

    token = credentials.credentials if credentials else ""
    mcp_url = _resolve_mcp_url(request)
    try:
        result = await run_genie_turn(
            db=db,
            user=current_user,
            bearer_token=token,
            mcp_url=mcp_url,
            user_message="confirm and place order",
            session_id=session_id,
        )
        return GenieChatResponse(**result)
    except GenieError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
