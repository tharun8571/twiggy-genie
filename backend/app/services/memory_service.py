import re
import uuid
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.conversation import GenieUserMemory

CUISINE_PATTERNS = [
    ("South Indian", re.compile(r"\bsouth indian\b", re.I)),
    ("North Indian", re.compile(r"\bnorth indian\b", re.I)),
    ("Biryani", re.compile(r"\bbiryani\b", re.I)),
    ("Chinese", re.compile(r"\bchinese\b", re.I)),
    ("Desserts", re.compile(r"\bdessert(s)?\b", re.I)),
    ("Street Food", re.compile(r"\bstreet food\b", re.I)),
]


def extract_and_save_memories(
    db: Session, user_id: uuid.UUID, text: str, thread_id: uuid.UUID | None = None
) -> None:
    """Controlled extraction of stable user food preferences into genie_user_memories."""
    extracted: dict[str, str] = {}
    lower = text.lower()

    if re.search(r"\b(i am|i'm|prefer|usually)\s+(vegetarian|veg)\b", lower):
        extracted["preferred_diet"] = "veg"
    elif re.search(r"\b(i am|i'm|prefer)\s+jain\b", lower):
        extracted["preferred_diet"] = "jain"

    if re.search(r"\b(mild|less spicy|not spicy|low spice)\b", lower):
        extracted["spice_preference"] = "mild"
    elif re.search(r"\b(very spicy|extra spicy|super spicy)\b", lower):
        extracted["spice_preference"] = "high"

    for cuisine, pattern in CUISINE_PATTERNS:
        if re.search(r"\b(like|love|prefer|crave)\b", lower) and pattern.search(text):
            extracted["preferred_cuisine"] = cuisine
            break

    for key, val in extracted.items():
        stmt = (
            pg_insert(GenieUserMemory)
            .values(
                user_id=user_id,
                memory_key=key,
                memory_value=val,
                source_thread_id=thread_id,
            )
            .on_conflict_do_update(
                index_elements=["user_id", "memory_key"],
                set_={"memory_value": val, "source_thread_id": thread_id},
            )
        )
        db.execute(stmt)
    if extracted:
        db.commit()


def list_user_memories(db: Session, user_id: uuid.UUID) -> list[GenieUserMemory]:
    return list(
        db.scalars(
            select(GenieUserMemory)
            .where(GenieUserMemory.user_id == user_id)
            .order_by(GenieUserMemory.updated_at.desc())
        ).all()
    )


def format_memories_for_prompt(db: Session, user_id: uuid.UUID) -> str:
    memories = list_user_memories(db, user_id)
    if not memories:
        return ""
    lines = [f"- {m.memory_key}: {m.memory_value}" for m in memories]
    return "\n\nSaved User Preferences (long-term memory):\n" + "\n".join(lines)


def delete_user_memory(db: Session, user_id: uuid.UUID, memory_id: uuid.UUID) -> bool:
    res = db.execute(
        delete(GenieUserMemory).where(
            GenieUserMemory.id == memory_id,
            GenieUserMemory.user_id == user_id,
        )
    )
    db.commit()
    return res.rowcount > 0


def clear_user_memories(db: Session, user_id: uuid.UUID) -> int:
    res = db.execute(delete(GenieUserMemory).where(GenieUserMemory.user_id == user_id))
    db.commit()
    return res.rowcount


def save_order_memory(
    db: Session, user_id: uuid.UUID, restaurant_name: str, dish_names: list[str]
) -> None:
    """Record the user's latest ordered restaurant and dishes into genie_user_memories."""
    entries = {
        "favorite_restaurant": restaurant_name,
        "usual_dishes": dish_names[:5],
    }
    for key, val in entries.items():
        stmt = (
            pg_insert(GenieUserMemory)
            .values(user_id=user_id, memory_key=key, memory_value=val)
            .on_conflict_do_update(
                index_elements=["user_id", "memory_key"],
                set_={"memory_value": val},
            )
        )
        db.execute(stmt)
    db.commit()
