from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import ClientContext, get_client_context
from app.database import get_db
from app.models import ChatMessage, ChatSession, Document, QueryCache
from app.services.rag import answer_question_with_cache

router = APIRouter(
    prefix="/api/firms/{firm_id}/clients/{client_id}",
    tags=["chat"],
)


class ChatAskRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    document_id: UUID | None = None
    session_id: UUID | None = None


class ChatSessionCreate(BaseModel):
    title: str = Field(default="New Chat", min_length=1, max_length=255)


class ChatSessionOut(BaseModel):
    id: UUID
    firm_id: UUID
    client_id: UUID
    user_id: UUID
    title: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatMessageOut(BaseModel):
    id: UUID
    session_id: UUID
    role: str
    content: str
    citations_json: list[dict[str, Any]]
    cache_hit: bool
    created_at: datetime

    model_config = {"from_attributes": True}


@router.get("/chat/sessions", response_model=list[ChatSessionOut])
def list_chat_sessions(
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> list[ChatSessionOut]:
    sessions = (
        db.query(ChatSession)
        .filter(
            ChatSession.firm_id == ctx.firm.id,
            ChatSession.client_id == ctx.client.id,
            ChatSession.user_id == ctx.user.id,
        )
        .order_by(ChatSession.created_at.desc())
        .all()
    )
    return [ChatSessionOut.model_validate(s) for s in sessions]


@router.post(
    "/chat/sessions",
    response_model=ChatSessionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_chat_session(
    payload: ChatSessionCreate,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> ChatSessionOut:
    session = ChatSession(
        firm_id=ctx.firm.id,
        client_id=ctx.client.id,
        user_id=ctx.user.id,
        title=payload.title.strip(),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionOut.model_validate(session)


@router.get("/chat/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
def get_session_messages(
    session_id: UUID,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> list[ChatMessageOut]:
    session = (
        db.query(ChatSession)
        .filter(
            ChatSession.id == session_id,
            ChatSession.firm_id == ctx.firm.id,
            ChatSession.client_id == ctx.client.id,
            ChatSession.user_id == ctx.user.id,
        )
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found"
        )
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return [ChatMessageOut.model_validate(m) for m in msgs]


@router.post("/chat/ask")
def ask_question(
    payload: ChatAskRequest,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.document_id:
        doc = (
            db.query(Document)
            .filter(
                Document.id == payload.document_id,
                Document.firm_id == ctx.firm.id,
                Document.client_id == ctx.client.id,
            )
            .first()
        )
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found in this client workspace",
            )
        if doc.status != "Ready":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Document is not Ready yet (current status: {doc.status})",
            )

    session: ChatSession | None = None
    if payload.session_id:
        session = (
            db.query(ChatSession)
            .filter(
                ChatSession.id == payload.session_id,
                ChatSession.firm_id == ctx.firm.id,
                ChatSession.client_id == ctx.client.id,
                ChatSession.user_id == ctx.user.id,
            )
            .first()
        )
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found in this client workspace",
            )
    else:
        session = ChatSession(
            firm_id=ctx.firm.id,
            client_id=ctx.client.id,
            user_id=ctx.user.id,
            title=payload.query[:60],
        )
        db.add(session)
        db.flush()

    db.add(
        ChatMessage(
            session_id=session.id,
            firm_id=ctx.firm.id,
            client_id=ctx.client.id,
            role="user",
            content=payload.query,
            citations_json=[],
            cache_hit=False,
        )
    )
    db.commit()

    result = answer_question_with_cache(
        db=db,
        firm_id=ctx.firm.id,
        client=ctx.client,
        query=payload.query,
        document_id=payload.document_id,
    )

    assistant_msg = ChatMessage(
        session_id=session.id,
        firm_id=ctx.firm.id,
        client_id=ctx.client.id,
        role="assistant",
        content=result["answer"],
        citations_json=result["citations"],
        cache_hit=result["cache_hit"],
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "session_id": str(session.id),
        "message_id": str(assistant_msg.id),
        **result,
    }


@router.get("/cache/stats")
def get_cache_stats(
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    entries = (
        db.query(func.count(QueryCache.id))
        .filter(QueryCache.firm_id == ctx.firm.id, QueryCache.client_id == ctx.client.id)
        .scalar()
        or 0
    )
    total_hits = (
        db.query(func.coalesce(func.sum(QueryCache.hit_count), 0))
        .filter(QueryCache.firm_id == ctx.firm.id, QueryCache.client_id == ctx.client.id)
        .scalar()
        or 0
    )
    return {
        "firm_id": str(ctx.firm.id),
        "client_id": str(ctx.client.id),
        "index_version": ctx.client.index_version,
        "cached_entries": int(entries),
        "total_cache_hits": int(total_hits),
    }
