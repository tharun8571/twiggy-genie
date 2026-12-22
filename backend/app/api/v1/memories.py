import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models.conversation import GenieUserMemory
from app.models.user import User
from app.services.memory_service import clear_user_memories, delete_user_memory, list_user_memories

router = APIRouter(prefix="/memories", tags=["memories"])


class UpdateMemoryRequest(BaseModel):
    memory_value: str | dict | list | int | float | bool


@router.get("")
def get_memories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = list_user_memories(db, current_user.id)
    return [
        {
            "id": str(m.id),
            "memory_key": m.memory_key,
            "memory_value": m.memory_value,
            "updated_at": m.updated_at.isoformat(),
        }
        for m in rows
    ]


@router.patch("/{memory_id}")
def update_memory(
    memory_id: uuid.UUID,
    payload: UpdateMemoryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    mem = db.get(GenieUserMemory, memory_id)
    if not mem:
        raise AppError(status_code=404, code="MEMORY_NOT_FOUND", message="Memory not found.")
    if mem.user_id != current_user.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="Cannot modify another user's memory.")
    mem.memory_value = payload.memory_value
    db.commit()
    db.refresh(mem)
    return {"id": str(mem.id), "memory_key": mem.memory_key, "memory_value": mem.memory_value}


@router.delete("/{memory_id}")
def remove_memory(
    memory_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    deleted = delete_user_memory(db, current_user.id, memory_id)
    if not deleted:
        raise AppError(status_code=404, code="MEMORY_NOT_FOUND", message="Memory not found.")
    return {"status": "deleted", "id": str(memory_id)}


@router.delete("")
def clear_memories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    count = clear_user_memories(db, current_user.id)
    return {"status": "cleared", "deleted_count": count}
