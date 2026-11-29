import csv
import io
import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import validate_service_url
from app.models.core import Artwork, Collection, LibraryItem, ProviderConnection, MetadataOverride, ExternalIdentifier, Rating, User, UserPreference
from app.models.gaming import Game
from app.models.infrastructure import ActivityEvent, Service
from app.services.sync_service import run_provider_sync
from app.services.library_settings_service import update_library_settings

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
    timezone: Optional[str] = None
    date_format: Optional[str] = None
    time_format: Optional[str] = None
    duration_format: Optional[str] = None
    default_homepage: Optional[str] = None
    global_sync_enabled: Optional[bool] = None
    max_artwork_cache_mb: Optional[int] = None


class LibrarySettingsRequest(BaseModel):
    sort_by: Optional[Literal["title", "playtime", "last_played", "rating", "release_date", "status", "custom", "last_read", "recently_added", "progress", "total_books"]] = None
    sort_dir: Optional[Literal["asc", "desc"]] = None
    view_mode: Optional[Literal["grid", "list", "compact"]] = None
    card_size: Optional[Literal["small", "medium", "large"]] = None


class ImportJsonRequest(BaseModel):
    items: List[Dict[str, Any]]


class EpicImportPreviewRequest(BaseModel):
    raw_text: str
    format: str = "json"  # json | legendary | csv


class EpicImportConfirmRequest(BaseModel):
    games: List[Dict[str, Any]]
    duplicate_strategy: str = "skip"  # skip | update


class ClearAllDataRequest(BaseModel):
    confirmation: str


@router.get("/about")
def get_about(db: Session = Depends(get_db)):
    return {
        "app_name": "Nexus",
        "version": "0.2.0",
        "backend_version": "0.2.0",
        "migration_revision": "002_v02_production",
        "limitations": [
            "Steam API polling cannot detect exact executable start/stop times.",
            "Epic Games integration is import-only (Legendary JSON / CSV / manual).",
            "Komga progress changes record observed page deltas without fabricating reading duration.",
            "Hardware metrics (CPU/RAM/temps) require an external monitoring agent (deferred).",
        ],
    }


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
            "version": "0.2.0",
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
        pref = UserPreference(user_id=user.id, demo_mode_enabled=False)
        db.add(pref)
        db.commit()
    return {
        "app_name": pref.app_name,
        "theme": pref.theme,
        "accent_color": pref.accent_color,
        "sidebar_collapsed": pref.sidebar_collapsed,
        "default_library_view": pref.default_library_view,
        "card_size": pref.card_size,
        "library_settings": pref.library_settings or {},
        "dashboard_widgets": pref.dashboard_widgets,
        "timezone": pref.timezone,
        "date_format": pref.date_format,
        "time_format": pref.time_format,
        "duration_format": pref.duration_format,
        "default_homepage": pref.default_homepage,
        "global_sync_enabled": pref.global_sync_enabled,
        "max_artwork_cache_mb": pref.max_artwork_cache_mb,
    }


@router.patch("/preferences")
def update_preferences(
    payload: UpdatePreferencesRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not pref:
        pref = UserPreference(user_id=user.id, demo_mode_enabled=False)
        db.add(pref)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pref, k, v)
    db.commit()
    return {"updated": True}


@router.patch("/library-preferences/{scope}")
def patch_library_settings(scope: Literal["gaming", "library", "watch", "read"], payload: LibrarySettingsRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return update_library_settings(db, user.id, scope, payload.model_dump(exclude_none=True))


@router.post("/sync-all")
async def sync_all_providers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conns = db.scalars(
        select(ProviderConnection).where(
            ProviderConnection.user_id == user.id,
            ProviderConnection.is_enabled.is_(True),
            ProviderConnection.is_disconnected.is_(False),
        )
    ).all()
    results = []
    for c in conns:
        job = await run_provider_sync(db, c, sync_mode="incremental")
        results.append({"provider": c.name, "status": job.status, "items_processed": job.items_processed})
    return {"synced": len(results), "results": results}


@router.post("/pause-all")
def pause_all_providers(paused: bool = True, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conns = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id)).all()
    for c in conns:
        c.is_paused = paused
    db.commit()
    return {"paused": paused, "count": len(conns)}


@router.post("/cache/clear-artwork")
def clear_unused_artwork_cache(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    art_dir = settings.storage_path / "artwork"
    referenced = {a.file_path for a in db.scalars(select(Artwork)).all() if a.file_path}
    removed = 0
    if art_dir.exists():
        for f in art_dir.iterdir():
            if f.is_file() and f.name != ".gitkeep" and f.name not in referenced:
                f.unlink(missing_ok=True)
                removed += 1
    return {"removed_files": removed}


@router.post("/clear-all-data")
def clear_all_data(
    payload: ClearAllDataRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.confirmation != "CONFIRM_CLEAR_ALL":
        raise HTTPException(status_code=400, detail="Confirmation string 'CONFIRM_CLEAR_ALL' is required")
    db.execute(delete(ActivityEvent).where(ActivityEvent.user_id == user.id))
    db.execute(delete(Collection).where(Collection.user_id == user.id))
    db.execute(delete(LibraryItem).where(LibraryItem.user_id == user.id))
    db.commit()
    return {"cleared": True}


@router.post("/import/epic/preview")
def preview_epic_import(
    payload: EpicImportPreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Parse Legendary list-games JSON, generic JSON, or CSV and detect duplicates."""
    parsed_games: List[Dict[str, Any]] = []
    try:
        if payload.format in ("json", "legendary"):
            raw = json.loads(payload.raw_text)
            rows = raw if isinstance(raw, list) else raw.get("games", raw.get("items", []))
            for r in rows:
                title = r.get("app_title") or r.get("title") or r.get("name")
                if not title:
                    continue
                app_name = r.get("app_name") or r.get("external_id")
                meta = r.get("metadata") or {}
                parsed_games.append(
                    {
                        "title": title,
                        "external_id": app_name,
                        "developer": meta.get("developer") or r.get("developer"),
                        "description": meta.get("description") or r.get("description"),
                    }
                )
        elif payload.format == "csv":
            reader = csv.DictReader(io.StringIO(payload.raw_text))
            for r in reader:
                title = r.get("title") or r.get("Title") or r.get("name")
                if not title:
                    continue
                parsed_games.append(
                    {
                        "title": title.strip(),
                        "external_id": r.get("app_name") or r.get("id"),
                        "developer": r.get("developer") or r.get("Developer"),
                        "description": r.get("description"),
                    }
                )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse Epic export: {exc}") from exc

    existing_titles = {
        it.title.lower(): it.id
        for it in db.scalars(select(LibraryItem).where(LibraryItem.user_id == user.id, LibraryItem.media_type == "game")).all()
    }
    preview = []
    for g in parsed_games:
        is_dup = g["title"].lower() in existing_titles
        preview.append({**g, "is_duplicate": is_dup, "existing_id": existing_titles.get(g["title"].lower())})
    return {"total": len(preview), "duplicates": sum(1 for x in preview if x["is_duplicate"]), "games": preview}


@router.post("/import/epic/confirm")
def confirm_epic_import(
    payload: EpicImportConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    created = 0
    updated = 0
    skipped = 0
    for g in payload.games:
        title = g.get("title")
        if not title:
            continue
        existing = db.scalar(
            select(LibraryItem).where(
                LibraryItem.user_id == user.id,
                LibraryItem.media_type == "game",
                LibraryItem.title == title,
            )
        )
        if existing:
            if payload.duplicate_strategy == "update":
                overridden = {o.field_name for o in db.scalars(select(MetadataOverride).where(MetadataOverride.library_item_id == existing.id))}
                if g.get("developer") and "developer" not in overridden:
                    existing.developer = g["developer"]
                if g.get("description") and "description" not in overridden:
                    existing.description = g["description"]
                updated += 1
            else:
                skipped += 1
            continue
        item = LibraryItem(
            user_id=user.id,
            media_type="game",
            title=title,
            developer=g.get("developer"),
            description=g.get("description"),
            source="epic",
            status="not_played",
        )
        db.add(item)
        db.flush()
        db.add(Game(library_item_id=item.id))
        if g.get("external_id"):
            db.add(ExternalIdentifier(library_item_id=item.id, provider_type="epic", external_id=g["external_id"]))
        created += 1
    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}


@router.get("/export/json")
def export_json(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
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
                "rating": rating.score if rating else None,
                "effective_playtime_seconds": game.effective_playtime_seconds if game else None,
            }
        )
    payload = {
        "nexus_export_version": "0.2.0",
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
