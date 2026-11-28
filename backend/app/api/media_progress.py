from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.core import LibraryItem, User
from app.models.reading import Book, ReadingProgress, ReadingSeries, ReadingSession
from app.models.watching import WatchProgress, WatchSession
from app.services.activity_service import record_activity

router = APIRouter(tags=["progress"])


class WatchProgressUpdate(BaseModel):
    local_status_override: Optional[str] = None
    local_position_seconds: Optional[int] = Field(default=None, ge=0)
    completion_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    is_completed: Optional[bool] = None
    record_session_seconds: Optional[int] = Field(default=None, ge=0)


class ReadingProgressUpdate(BaseModel):
    reading_status: Optional[str] = None
    book_id: Optional[str] = None
    completed: Optional[bool] = None
    current_page: Optional[int] = Field(default=None, ge=0)


class ReadingSessionCreate(BaseModel):
    book_id: Optional[str] = None
    duration_seconds: int = Field(ge=0)
    pages_read: int = Field(default=0, ge=0)
    chapters_read: int = Field(default=0, ge=0)
    notes: Optional[str] = None


@router.put("/watch/{item_id}/progress")
def update_watch_progress(
    item_id: str,
    payload: WatchProgressUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id or item.media_type not in ("movie", "tv_show", "anime"):
        raise HTTPException(status_code=404, detail="Watchable item not found")

    wp = db.scalar(
        select(WatchProgress).where(
            WatchProgress.library_item_id == item.id,
            WatchProgress.episode_id.is_(None),
            WatchProgress.user_id == user.id,
        )
    )
    if not wp:
        wp = WatchProgress(library_item_id=item.id, user_id=user.id)
        db.add(wp)

    if payload.local_status_override is not None:
        wp.local_status_override = payload.local_status_override
        item.status = payload.local_status_override
    if payload.local_position_seconds is not None:
        wp.local_position_seconds = payload.local_position_seconds
    if payload.completion_percent is not None:
        wp.completion_percent = payload.completion_percent
    if payload.is_completed is not None:
        wp.is_completed = payload.is_completed
        if payload.is_completed:
            wp.completion_percent = 100.0
            item.status = "completed"

    if payload.record_session_seconds:
        now = datetime.now(timezone.utc)
        db.add(
            WatchSession(
                library_item_id=item.id,
                user_id=user.id,
                started_at=now,
                duration_seconds=payload.record_session_seconds,
                is_estimated=False,
                source="manual",
            )
        )
        record_activity(
            db=db,
            user_id=user.id,
            library_item_id=item.id,
            event_type="movie_watched" if item.media_type == "movie" else "episode_watched",
            title=f"Watched {item.title}",
            source_provider="manual",
            provenance="manual",
            occurred_at=now,
            duration_seconds=payload.record_session_seconds,
        )

    db.commit()
    return {"completion_percent": wp.completion_percent, "is_completed": wp.is_completed}


@router.put("/read/{item_id}/progress")
def update_reading_progress(
    item_id: str,
    payload: ReadingProgressUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    rs = db.get(ReadingSeries, item_id)
    if not item or not rs or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Reading series not found")

    if payload.reading_status is not None:
        rs.reading_status = payload.reading_status
        item.status = payload.reading_status

    if payload.book_id:
        book = db.get(Book, payload.book_id)
        if not book or book.series_id != item.id:
            raise HTTPException(status_code=404, detail="Book not found")
        rp = db.scalar(
            select(ReadingProgress).where(
                ReadingProgress.series_id == item.id,
                ReadingProgress.book_id == book.id,
                ReadingProgress.user_id == user.id,
            )
        )
        if not rp:
            rp = ReadingProgress(series_id=item.id, book_id=book.id, user_id=user.id)
            db.add(rp)
        if payload.completed is not None:
            rp.local_completed_override = payload.completed
            if payload.completed:
                record_activity(
                    db=db,
                    user_id=user.id,
                    library_item_id=item.id,
                    event_type="manga_book_completed",
                    title=f"Completed {item.title} - {book.title}",
                    source_provider="manual",
                    provenance="manual",
                    occurred_at=datetime.now(timezone.utc),
                )
        if payload.current_page is not None:
            rp.local_page_override = payload.current_page

    db.commit()
    return {"reading_status": rs.reading_status}


@router.post("/read/{item_id}/sessions", status_code=status.HTTP_201_CREATED)
def create_reading_session(
    item_id: str,
    payload: ReadingSessionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    rs = db.get(ReadingSeries, item_id)
    if not item or not rs or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Reading series not found")

    now = datetime.now(timezone.utc)
    sess = ReadingSession(
        series_id=item.id,
        book_id=payload.book_id,
        user_id=user.id,
        started_at=now,
        duration_seconds=payload.duration_seconds,
        pages_read=payload.pages_read,
        chapters_read=payload.chapters_read,
        source="manual",
        notes=payload.notes,
    )
    db.add(sess)
    record_activity(
        db=db,
        user_id=user.id,
        library_item_id=item.id,
        event_type="reading_session_recorded",
        title=f"Read {item.title}",
        description=payload.notes,
        source_provider="manual",
        provenance="measured",
        occurred_at=now,
        duration_seconds=payload.duration_seconds,
        progress_info={"pages_read": payload.pages_read, "chapters_read": payload.chapters_read},
    )
    db.commit()
    return {"id": sess.id, "duration_seconds": sess.duration_seconds}
