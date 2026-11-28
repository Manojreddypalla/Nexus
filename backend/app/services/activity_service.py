from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.infrastructure import ActivityEvent, SuppressedActivityEvent


def record_activity(
    db: Session,
    user_id: str,
    event_type: str,
    title: str,
    library_item_id: Optional[str] = None,
    provider_connection_id: Optional[str] = None,
    description: Optional[str] = None,
    notes: Optional[str] = None,
    source_provider: str = "manual",
    provenance: str = "manual",
    occurred_at: Optional[datetime] = None,
    started_at: Optional[datetime] = None,
    ended_at: Optional[datetime] = None,
    duration_seconds: Optional[int] = None,
    progress_info: Optional[Dict[str, Any]] = None,
    progress_before: Optional[Dict[str, Any]] = None,
    progress_after: Optional[Dict[str, Any]] = None,
    dedup_key: Optional[str] = None,
) -> Optional[ActivityEvent]:
    """Create an ActivityEvent, respecting dedup_key and user-suppressed events."""
    if dedup_key:
        suppressed = db.scalar(
            select(SuppressedActivityEvent.id).where(
                SuppressedActivityEvent.user_id == user_id,
                SuppressedActivityEvent.dedup_key == dedup_key,
            )
        )
        if suppressed:
            return None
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
        notes=notes,
        source_provider=source_provider,
        provenance=provenance,
        occurred_at=occurred_at,
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=duration_seconds,
        progress_info=progress_info or {},
        progress_before=progress_before,
        progress_after=progress_after,
        dedup_key=dedup_key,
        is_demo=False,
    )
    db.add(event)
    return event


def activity_category(event, media_type=None):
    """One classification for dashboard charts, Statistics and Calendar."""
    if media_type == "game":
        return "gaming"
    if media_type in ("movie", "tv_show", "anime"):
        return "watching"
    if media_type in ("manga", "comic"):
        return "reading"
    kind = event.event_type
    if "game" in kind or "steam" in kind:
        return "gaming"
    if any(term in kind for term in ("movie", "episode", "watch", "jellyfin")):
        return "watching"
    if any(term in kind for term in ("read", "manga", "komga")):
        return "reading"
    return "other"
