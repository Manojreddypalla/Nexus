import csv
import io
import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import validate_service_url
from app.models.core import Collection, LibraryItem, Rating, User, UserPreference
from app.models.gaming import Game
from app.models.infrastructure import Service
from app.services.demo_service import clear_demo_data, seed_demo_data

router = APIRouter(prefix="/system", tags=["system"])


class CreateServiceRequest(BaseModel):
    name: str
    service_type: str = "custom"
    url: str
    health_endpoint: Optional[str] = None


class UpdatePreferencesRequest(BaseModel):
    app_name: Optional[str] = None
    theme: Optional[str] = None
    accent_color: Optional[str] = None
    sidebar_collapsed: Optional[bool] = None
    default_library_view: Optional[str] = None
    card_size: Optional[str] = None
    dashboard_widgets: Optional[List[Dict[str, Any]]] = None
    demo_mode_enabled: Optional[bool] = None


class ImportJsonRequest(BaseModel):
    items: List[Dict[str, Any]]


@router.get("/services")
def list_services(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    services = db.scalars(select(Service).where(Service.user_id == user.id)).all()
    result = [
        {
            "id": "nexus-backend",
            "name": "Nexus Backend",
            "service_type": "nexus",
            "url": "/api/v1",
            "status": "online",
            "response_time_ms": 1,
            "version": "0.1.0",
            "last_checked_at": datetime.now(timezone.utc).isoformat(),
            "last_error": None,
        }
    ]
    for s in services:
        result.append(
            {
                "id": s.id,
                "name": s.name,
                "service_type": s.service_type,
                "url": s.url,
                "status": s.status,
                "response_time_ms": s.response_time_ms,
                "version": s.version,
                "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                "last_error": s.last_error,
            }
        )
    return result


@router.post("/services", status_code=status.HTTP_201_CREATED)
def create_service(
    payload: CreateServiceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        clean_url = validate_service_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    svc = Service(
        user_id=user.id,
        name=payload.name,
        service_type=payload.service_type,
        url=clean_url,
        health_endpoint=payload.health_endpoint,
        status="unknown",
    )
    db.add(svc)
    db.commit()
    return {"id": svc.id, "name": svc.name, "url": svc.url}


@router.post("/services/{svc_id}/check")
async def check_service_health(
    svc_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = db.get(Service, svc_id)
    if not svc or svc.user_id != user.id:
        raise HTTPException(status_code=404, detail="Service not found")
    target = svc.health_endpoint or svc.url
    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(target)
        elapsed = int((time.monotonic() - start) * 1000)
        svc.response_time_ms = elapsed
        svc.last_checked_at = datetime.now(timezone.utc)
        svc.status = "online" if resp.status_code < 500 else "degraded"
        svc.last_error = None if resp.status_code < 500 else f"HTTP {resp.status_code}"
    except httpx.HTTPError as exc:
        svc.status = "offline"
        svc.last_checked_at = datetime.now(timezone.utc)
        svc.last_error = str(exc)
    db.commit()
    return {"id": svc.id, "status": svc.status, "response_time_ms": svc.response_time_ms, "last_error": svc.last_error}


@router.delete("/services/{svc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_service(svc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    svc = db.get(Service, svc_id)
    if not svc or svc.user_id != user.id:
        raise HTTPException(status_code=404, detail="Service not found")
    db.delete(svc)
    db.commit()


@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not pref:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
        db.commit()
    return {
        "app_name": pref.app_name,
        "theme": pref.theme,
        "accent_color": pref.accent_color,
        "sidebar_collapsed": pref.sidebar_collapsed,
        "default_library_view": pref.default_library_view,
        "card_size": pref.card_size,
        "dashboard_widgets": pref.dashboard_widgets,
        "demo_mode_enabled": pref.demo_mode_enabled,
    }


@router.patch("/preferences")
def update_preferences(
    payload: UpdatePreferencesRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not pref:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pref, k, v)
    db.commit()
    return {"updated": True}


@router.post("/demo/seed")
def seed_demo(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return seed_demo_data(db, user.id)


@router.post("/demo/clear")
def clear_demo(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    removed = clear_demo_data(db, user.id)
    return {"removed": removed}


@router.get("/export/json")
def export_json(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Export user library and collections as JSON. Strictly excludes credentials and API keys."""
    items = db.scalars(select(LibraryItem).where(LibraryItem.user_id == user.id)).all()
    cols = db.scalars(select(Collection).where(Collection.user_id == user.id)).all()
    exported_items = []
    for it in items:
        rating = db.scalar(select(Rating).where(Rating.library_item_id == it.id, Rating.user_id == user.id))
        game = db.get(Game, it.id) if it.media_type == "game" else None
        exported_items.append(
            {
                "id": it.id,
                "media_type": it.media_type,
                "title": it.title,
                "description": it.description,
                "release_date": it.release_date,
                "genres": it.genres,
                "developer": it.developer,
                "publisher": it.publisher,
                "author": it.author,
                "source": it.source,
                "status": it.status,
                "is_favorite": it.is_favorite,
                "is_demo": it.is_demo,
                "rating": rating.score if rating else None,
                "effective_playtime_seconds": game.effective_playtime_seconds if game else None,
            }
        )
    payload = {
        "nexus_export_version": "1.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "items": exported_items,
        "collections": [{"name": c.name, "description": c.description} for c in cols],
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=nexus-export.json"},
    )


@router.get("/export/csv")
def export_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.scalars(select(LibraryItem).where(LibraryItem.user_id == user.id)).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "media_type", "title", "status", "source", "release_date", "genres", "is_favorite"])
    for it in items:
        writer.writerow([it.id, it.media_type, it.title, it.status, it.source, it.release_date or "", ";".join(it.genres or []), it.is_favorite])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nexus-export.csv"},
    )


@router.post("/import/json")
def import_json(
    payload: ImportJsonRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    created = 0
    for row in payload.items:
        title = row.get("title")
        media_type = row.get("media_type", "game")
        if not title or media_type not in ("game", "movie", "tv_show", "anime", "manga", "comic"):
            continue
        existing = db.scalar(
            select(LibraryItem).where(
                LibraryItem.user_id == user.id,
                LibraryItem.title == title,
                LibraryItem.media_type == media_type,
            )
        )
        if existing:
            continue
        it = LibraryItem(
            user_id=user.id,
            media_type=media_type,
            title=title,
            description=row.get("description"),
            release_date=row.get("release_date"),
            genres=row.get("genres") or [],
            developer=row.get("developer"),
            publisher=row.get("publisher"),
            author=row.get("author"),
            source=row.get("source") or "import",
            status=row.get("status") or "not_played",
            is_favorite=bool(row.get("is_favorite", False)),
        )
        db.add(it)
        db.flush()
        if media_type == "game":
            db.add(Game(library_item_id=it.id, effective_playtime_seconds=int(row.get("effective_playtime_seconds") or 0)))
        created += 1
    db.commit()
    return {"imported": created}
