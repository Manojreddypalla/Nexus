from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.service import get_dashboard_summary, get_detailed_analytics
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.core import LibraryItem, User
from app.models.infrastructure import ActivityEvent, SuppressedActivityEvent
from app.services.activity_service import activity_category, record_activity

router = APIRouter(tags=["analytics"])


class CreateActivityRequest(BaseModel):
    library_item_id: Optional[str] = None
    event_type: str = "manual_activity"
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    notes: Optional[str] = None
    occurred_at: datetime
    duration_seconds: Optional[int] = Field(default=None, ge=0)
    source_provider: str = "manual"


class UpdateActivityRequest(BaseModel):
    library_item_id: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    notes: Optional[str] = None
    occurred_at: Optional[datetime] = None
    duration_seconds: Optional[int] = Field(default=None, ge=0)


@router.get("/activity")
def get_activity_timeline(
    media_type: Optional[str] = None,
    source_provider: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    events = db.scalars(
        select(ActivityEvent)
        .where(ActivityEvent.user_id == user.id)
        .order_by(ActivityEvent.occurred_at.desc().nullslast(), ActivityEvent.created_at.desc())
        .limit(limit)
    ).all()

    result = []
    for ev in events:
        item = db.get(LibraryItem, ev.library_item_id) if ev.library_item_id else None
        if media_type and (not item or item.media_type != media_type):
            continue
        if source_provider and ev.source_provider != source_provider:
            continue
        result.append(
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "title": ev.title,
                "description": ev.description,
                "notes": ev.notes,
                "source_provider": ev.source_provider,
                "provenance": ev.provenance,
                "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
                "duration_seconds": ev.duration_seconds,
                "progress_info": ev.progress_info,
                "progress_before": ev.progress_before,
                "progress_after": ev.progress_after,
                "item": {"id": item.id, "title": item.title, "media_type": item.media_type} if item else None,
            }
        )
    return result


@router.post("/activity", status_code=status.HTTP_201_CREATED)
def create_manual_activity(
    payload: CreateActivityRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    occ = payload.occurred_at
    if occ.tzinfo is None:
        occ = occ.replace(tzinfo=timezone.utc)
    ev = record_activity(
        db=db,
        user_id=user.id,
        library_item_id=payload.library_item_id,
        event_type=payload.event_type,
        title=payload.title,
        description=payload.description,
        notes=payload.notes,
        source_provider=payload.source_provider,
        provenance="manual",
        occurred_at=occ,
        duration_seconds=payload.duration_seconds,
    )
    db.commit()
    return {"id": ev.id, "title": ev.title, "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None}


@router.patch("/activity/{event_id}")
def update_activity(
    event_id: str,
    payload: UpdateActivityRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.get(ActivityEvent, event_id)
    if not ev or ev.user_id != user.id:
        raise HTTPException(status_code=404, detail="Activity event not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if k == "occurred_at" and v is not None and v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        setattr(ev, k, v)
    db.commit()
    return {"id": ev.id, "title": ev.title}


@router.delete("/activity/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_activity(
    event_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.get(ActivityEvent, event_id)
    if not ev or ev.user_id != user.id:
        raise HTTPException(status_code=404, detail="Activity event not found")
    if ev.dedup_key:
        db.add(SuppressedActivityEvent(user_id=user.id, dedup_key=ev.dedup_key))
    db.delete(ev)
    db.commit()


@router.get("/calendar")
def get_calendar_month(
    year: int = Query(default=2026, ge=2000, le=2100),
    month: int = Query(default=11, ge=1, le=12),
    media_category: Optional[str] = None,  # gaming | watching | reading
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month + 1, 1, tzinfo=timezone.utc)

    events = db.scalars(
        select(ActivityEvent)
        .where(
            ActivityEvent.user_id == user.id,
            ActivityEvent.occurred_at.is_not(None),
            ActivityEvent.occurred_at >= start,
            ActivityEvent.occurred_at < end,
        )
        .order_by(ActivityEvent.occurred_at.asc())
    ).all()

    by_day: dict[str, list] = defaultdict(list)
    for ev in events:
        item = db.get(LibraryItem, ev.library_item_id) if ev.library_item_id else None
        mtype = item.media_type if item else None
        cat = activity_category(ev, mtype)
        if media_category and cat != media_category:
            continue
        day_key = ev.occurred_at.date().isoformat()
        by_day[day_key].append(
            {
                "id": ev.id,
                "title": ev.title,
                "category": cat,
                "event_type": ev.event_type,
                "source_provider": ev.source_provider,
                "provenance": ev.provenance,
                "duration_seconds": ev.duration_seconds,
                "occurred_at": ev.occurred_at.isoformat(),
                "item_id": item.id if item else None,
            }
        )
    return {"year": year, "month": month, "days": dict(by_day)}


@router.get("/analytics/dashboard")
def get_dashboard_analytics(
    activity_days: int = Query(default=30, ge=7, le=365),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dashboard_summary(db, user.id, activity_days=activity_days)


@router.get("/analytics/overview")
def get_detailed_analytics_endpoint(
    year: Optional[int] = Query(default=None, ge=2000, le=2100),
    days: int = Query(default=365, ge=7, le=1095),
    media_category: Optional[str] = None,
    range_preset: str = Query(default="this_year"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_detailed_analytics(
        db,
        user.id,
        year=year,
        days=days,
        media_category=media_category,
        range_preset=range_preset,
        start_date=start_date,
        end_date=end_date,
    )
