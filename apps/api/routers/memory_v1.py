"""API v1 router for Memory & Knowledge Engine."""

from datetime import datetime
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.memory.service import correct_memory, create_memory, query_memories
from infrastructure.database.models import Memory
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/memories", tags=["memories-v1"])


class MemoryCreate(BaseModel):
    scope: str
    owner_id: str = Field(..., min_length=1, max_length=100)
    title: str = Field(..., min_length=2, max_length=250)
    content: str = Field(..., min_length=1)
    source_type: str = "user_input"
    source_ref: str = ""
    trust_level: str = "verified"
    expires_at: datetime | None = None
    created_by_agent_id: str | None = None


class MemoryCorrectRequest(BaseModel):
    new_content: str = Field(..., min_length=1)
    conflict_notes: str | None = None
    mark_resolved: bool = True


def _serialize_memory(m: Memory) -> dict[str, Any]:
    return {
        "id": m.id,
        "scope": m.scope,
        "owner_id": m.owner_id,
        "title": m.title,
        "content": m.content,
        "source_type": m.source_type,
        "source_ref": m.source_ref,
        "trust_level": m.trust_level,
        "is_conflict": m.is_conflict,
        "conflict_notes": m.conflict_notes,
        "expires_at": m.expires_at.isoformat() if m.expires_at else None,
        "created_by_agent_id": m.created_by_agent_id,
        "created_at": m.created_at.isoformat(),
    }


@router.post("", status_code=201)
def create_memory_endpoint(payload: MemoryCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        mem = create_memory(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_memory(mem)


@router.get("/query")
def query_memories_endpoint(
    scope: str | None = Query(default=None),
    owner_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    requesting_agent_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    try:
        items = query_memories(
            db,
            scope=scope,
            owner_id=owner_id,
            search=search,
            requesting_agent_id=requesting_agent_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return [_serialize_memory(m) for m in items]


@router.post("/{memory_id}/flag-conflict")
def flag_conflict_endpoint(memory_id: str, notes: str = "", db: Session = Depends(get_db)) -> dict[str, Any]:
    mem = db.query(Memory).filter(Memory.id == memory_id).first()
    if not mem:
        raise HTTPException(status_code=404, detail="Memory not found.")
    mem.is_conflict = True
    mem.conflict_notes = notes
    db.commit()
    db.refresh(mem)
    return _serialize_memory(mem)


@router.post("/{memory_id}/correct")
def correct_memory_endpoint(memory_id: str, payload: MemoryCorrectRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    mem = db.query(Memory).filter(Memory.id == memory_id).first()
    if not mem:
        raise HTTPException(status_code=404, detail="Memory not found.")
    updated = correct_memory(
        db,
        memory=mem,
        new_content=payload.new_content,
        conflict_notes=payload.conflict_notes,
        mark_resolved=payload.mark_resolved,
    )
    return _serialize_memory(updated)
