from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import ActivityLog, User, utcnow


def log_activity(
    db: Session,
    action: str,
    actor: User | None,
    entity_type: str,
    entity_id: str | int,
    summary: str,
    event_id: int | None = None,
    created_at=None,
) -> None:
    """Adds an activity row to the caller's transaction (committed together with the change)."""
    db.add(
        ActivityLog(
            action=action,
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else None,
            entity_type=entity_type,
            entity_id=str(entity_id),
            event_id=event_id,
            summary=summary[:300],
            created_at=created_at or utcnow(),
        )
    )
