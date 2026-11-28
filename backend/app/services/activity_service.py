from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.infrastructure import ActivityEvent


def record_activity(
    db: Session,
    user_id: str,
    event_type: str,
    title: str,
    library_item_id: Optional[str] = None,
    provider_connection_id: Optional[str] = None,
    description: Optional[str] = None,
    source_provider: str = "manual",
    provenance: str = "manual",
    occurred_at: Optional[datetime] = None,
    duration_seconds: Optional[int] = None,
    progress_info: Optional[Dict[str, Any]] = None,
    dedup_key: Optional[str] = None,
    is_demo: bool = False,
) -> ActivityEvent:
    """Create an ActivityEvent, deduplicating by dedup_key if provided."""
    if dedup_key:
        existing = db.scalar(select(ActivityEvent).where(ActivityEvent.dedup_key == dedup_key))
        if existing:
            return existing

    event = ActivityEvent(
        user_id=user_id,
        library_item_id=library_item_id,
        provider_connection_id=provider_connection_id,
        event_type=event_type,
        title=title,
        description=description,
        source_provider=source_provider,
        provenance=provenance,
        occurred_at=occurred_at,
        duration_seconds=duration_seconds,
        progress_info=progress_info or {},
        dedup_key=dedup_key,
        is_demo=is_demo,
    )
    db.add(event)
    return event
