import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.library import _serialize_item_summary
from app.core.database import get_db
from app.core.security import decrypt_secret
from app.models.core import LibraryItem, ProviderConnection, ProviderLibrary, User
from app.models.watching import Episode, JellyfinQueueItem, Movie, TelevisionSeries, WatchProgress
from app.providers.jellyfin import JellyfinProvider
from app.services.sync_service import _sync_jellyfin_queues
from app.services.library_summary_service import SummaryData, load_summary_data

router = APIRouter(prefix="/watch", tags=["watch"])


def _serialize_watch_items(db, items):
    related = load_summary_data(db, items)
    return [_serialize_watch_item(db, item, related) for item in items]


def _serialize_watch_item(db: Session, item: LibraryItem, related: Optional[SummaryData] = None) -> Dict[str, Any]:
    related = related if related is not None else load_summary_data(db, [item])
    data = _serialize_item_summary(db, item, related)
    wp = related.watch_progress.get((item.user_id, item.id))
    runtime = None
    if item.media_type == "movie":
        m = related.movies.get(item.id)
        runtime = m.runtime_seconds if m else None
    elif item.media_type in ("tv_show", "anime"):
        tv = related.television.get(item.id)
        runtime = tv.episode_runtime_seconds if tv else None

    plib = related.provider_libraries.get(item.provider_library_id)
    data.update(
        {
            "in_watchlist": item.in_watchlist,
            "provider_is_favorite": item.provider_is_favorite,
            "community_rating": item.community_rating,
            "critic_rating": item.critic_rating,
            "official_rating": item.official_rating,
            "library_name": plib.display_name or plib.original_name if plib else None,
            "date_created_provider": item.date_created_provider.isoformat() if item.date_created_provider else None,
            "runtime_seconds": runtime,
            "watch_progress": {
                "is_completed": wp.is_completed if wp else False,
                "provider_watched": wp.provider_watched if wp else False,
                "position_seconds": wp.provider_position_seconds if wp else 0,
                "completion_percent": wp.completion_percent if wp else 0.0,
                "play_count": wp.provider_play_count if wp else 0,
                "last_played_at": wp.provider_last_played_at.isoformat() if wp and wp.provider_last_played_at else None,
            },
        }
    )
    return data


@router.get("/all-media")
def get_all_watch_media(
    library_id: Optional[str] = None,
    media_type: Optional[str] = None,
    genre: Optional[str] = None,
    year: Optional[str] = None,
    watched_status: Optional[str] = None,  # watched | unwatched | in_progress
    favorite: Optional[bool] = None,
    in_watchlist: Optional[bool] = None,
    min_rating: Optional[float] = None,
    search: Optional[str] = None,
    sort_by: str = "title",
    sort_dir: str = "asc",
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(LibraryItem).where(
        LibraryItem.user_id == user.id,
        LibraryItem.media_type.in_(["movie", "tv_show", "anime"]),
        LibraryItem.is_archived.is_(False),
        LibraryItem.is_hidden.is_(False),
    )
    if library_id:
        stmt = stmt.where(LibraryItem.provider_library_id == library_id)
    if media_type:
        stmt = stmt.where(LibraryItem.media_type == media_type)
    if favorite is not None:
        stmt = stmt.where(LibraryItem.is_favorite == favorite)
    if in_watchlist is not None:
        stmt = stmt.where(LibraryItem.in_watchlist == in_watchlist)
    if search:
        stmt = stmt.where(LibraryItem.title.ilike(f"%{search}%"))

    items = db.scalars(stmt).all()
    if genre:
        g_low = genre.lower()
        items = [it for it in items if any(g_low == g.lower() for g in (it.genres or []))]
    if year:
        items = [it for it in items if (it.release_date or "").startswith(year)]

    related = load_summary_data(db, items)
    serialized = [_serialize_watch_item(db, it, related) for it in items]

    if watched_status == "watched":
        serialized = [x for x in serialized if x["watch_progress"]["is_completed"]]
    elif watched_status == "unwatched":
        serialized = [x for x in serialized if not x["watch_progress"]["is_completed"] and x["watch_progress"]["completion_percent"] == 0]
    elif watched_status == "in_progress":
        serialized = [x for x in serialized if not x["watch_progress"]["is_completed"] and x["watch_progress"]["completion_percent"] > 0]

    if min_rating is not None:
        serialized = [x for x in serialized if (x.get("rating") or 0.0) >= min_rating]

    reverse = sort_dir.lower() == "desc"
    if sort_by == "release_date":
        serialized.sort(key=lambda x: x.get("release_date") or "", reverse=reverse)
    elif sort_by == "recently_added":
        serialized.sort(key=lambda x: x.get("date_created_provider") or x.get("created_at") or "", reverse=reverse)
    elif sort_by == "last_watched":
        serialized.sort(key=lambda x: x["watch_progress"].get("last_played_at") or "", reverse=reverse)
    elif sort_by == "runtime":
        serialized.sort(key=lambda x: x.get("runtime_seconds") or 0, reverse=reverse)
    elif sort_by == "community_rating":
        serialized.sort(key=lambda x: x.get("community_rating") or 0.0, reverse=reverse)
    elif sort_by == "personal_rating":
        serialized.sort(key=lambda x: x.get("rating") or 0.0, reverse=reverse)
    elif sort_by == "completion":
        serialized.sort(key=lambda x: x["watch_progress"].get("completion_percent") or 0.0, reverse=reverse)
    elif sort_by == "play_count":
        serialized.sort(key=lambda x: x["watch_progress"].get("play_count") or 0, reverse=reverse)
    else:
        serialized.sort(key=lambda x: (x.get("title") or "").lower(), reverse=reverse)

    return {"total": len(serialized), "items": serialized[offset : offset + limit]}


@router.get("/continue-watching")
def get_continue_watching(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(JellyfinQueueItem)
        .where(JellyfinQueueItem.user_id == user.id, JellyfinQueueItem.queue_type == "resume")
        .order_by(JellyfinQueueItem.position_order)
    ).all()
    return [_serialize_queue_item(r) for r in rows]


@router.get("/next-up")
def get_next_up(
    series_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(JellyfinQueueItem)
        .where(JellyfinQueueItem.user_id == user.id, JellyfinQueueItem.queue_type == "next_up")
        .order_by(JellyfinQueueItem.position_order)
    )
    if series_id:
        stmt = stmt.where(JellyfinQueueItem.library_item_id == series_id)
    rows = db.scalars(stmt).all()
    return [_serialize_queue_item(r) for r in rows]


def _serialize_queue_item(r: JellyfinQueueItem) -> Dict[str, Any]:
    remaining = max(0, (r.runtime_seconds or 0) - r.position_seconds) if r.runtime_seconds else None
    return {
        "id": r.id,
        "jellyfin_item_id": r.jellyfin_item_id,
        "library_item_id": r.library_item_id,
        "title": r.title,
        "series_title": r.series_title,
        "media_type": r.media_type,
        "season_number": r.season_number,
        "episode_number": r.episode_number,
        "overview": r.overview,
        "position_seconds": r.position_seconds,
        "runtime_seconds": r.runtime_seconds,
        "remaining_seconds": remaining,
        "completion_percent": r.completion_percent,
        "last_played_at": r.last_played_at.isoformat() if r.last_played_at else None,
        "image_url": r.image_url,
        "external_url": r.external_url,
    }


@router.get("/now-watching")
async def get_now_watching(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conns = db.scalars(
        select(ProviderConnection).where(
            ProviderConnection.user_id == user.id,
            ProviderConnection.provider_type == "jellyfin",
            ProviderConnection.is_enabled.is_(True),
            ProviderConnection.is_disconnected.is_(False),
        )
    ).all()
    sessions = []
    for c in conns:
        creds = json.loads(decrypt_secret(c.encrypted_credentials) or "{}") if c.encrypted_credentials else {}
        jf = JellyfinProvider(base_url=c.base_url, credentials=creds, config=c.config_json)
        for s in await jf.fetch_active_sessions():
            s["server_name"] = c.name
            s["image_url"] = f"/api/v1/artwork/jellyfin/{c.id}/{s['item_id']}?kind=Primary"
            sessions.append(s)
    return {"checked_at": datetime.now(timezone.utc).isoformat(), "sessions": sessions}


@router.get("/recently-watched")
def get_recently_watched(
    range_filter: str = Query(default="all", alias="range"),  # all | today | 7d | 30d | year
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    cutoff = None
    if range_filter == "today":
        cutoff = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif range_filter == "7d":
        cutoff = now - timedelta(days=7)
    elif range_filter == "30d":
        cutoff = now - timedelta(days=30)
    elif range_filter == "year":
        cutoff = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)

    wps = db.scalars(
        select(WatchProgress)
        .where(
            WatchProgress.user_id == user.id,
            WatchProgress.provider_last_played_at.is_not(None),
        )
        .order_by(WatchProgress.provider_last_played_at.desc())
        .limit(100)
    ).all()
    item_ids = []
    for wp in wps:
        lp = wp.provider_last_played_at
        if lp and lp.tzinfo is None:
            lp = lp.replace(tzinfo=timezone.utc)
        if cutoff and lp and lp < cutoff:
            continue
        item_ids.append(wp.library_item_id)
    by_id = {item.id: item for item in db.scalars(select(LibraryItem).where(LibraryItem.id.in_(item_ids), LibraryItem.user_id == user.id, LibraryItem.media_type.in_(["movie", "tv_show", "anime"])))}
    return _serialize_watch_items(db, [by_id[item_id] for item_id in item_ids if item_id in by_id])


@router.get("/recently-added")
def get_recently_added(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.scalars(
        select(LibraryItem)
        .where(
            LibraryItem.user_id == user.id,
            LibraryItem.media_type.in_(["movie", "tv_show", "anime"]),
            LibraryItem.is_archived.is_(False),
        )
        .order_by(LibraryItem.date_created_provider.desc().nullslast(), LibraryItem.created_at.desc())
        .limit(40)
    ).all()
    return _serialize_watch_items(db, items)


@router.get("/library/{lib_id}")
def get_jellyfin_library_view(lib_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lib = db.get(ProviderLibrary, lib_id)
    if not lib:
        raise HTTPException(status_code=404, detail="Library not found")
    items = db.scalars(
        select(LibraryItem).where(
            LibraryItem.user_id == user.id,
            LibraryItem.provider_library_id == lib.id,
            LibraryItem.is_archived.is_(False),
        )
    ).all()
    serialized = _serialize_watch_items(db, items)
    watched = sum(1 for x in serialized if x["watch_progress"]["is_completed"])
    in_prog = sum(1 for x in serialized if not x["watch_progress"]["is_completed"] and x["watch_progress"]["completion_percent"] > 0)
    return {
        "library": {
            "id": lib.id,
            "display_name": lib.display_name or lib.original_name,
            "original_name": lib.original_name,
            "media_category": lib.media_category,
            "total_count": len(serialized),
            "watched_count": watched,
            "unwatched_count": len(serialized) - watched,
            "continue_watching_count": in_prog,
        },
        "items": serialized,
    }


@router.post("/refresh-queues")
async def refresh_watch_queues(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conns = db.scalars(
        select(ProviderConnection).where(
            ProviderConnection.user_id == user.id,
            ProviderConnection.provider_type == "jellyfin",
            ProviderConnection.is_enabled.is_(True),
            ProviderConnection.is_disconnected.is_(False),
        )
    ).all()
    for c in conns:
        creds = json.loads(decrypt_secret(c.encrypted_credentials) or "{}") if c.encrypted_credentials else {}
        jf = JellyfinProvider(base_url=c.base_url, credentials=creds, config=c.config_json)
        await _sync_jellyfin_queues(db, c, jf)
    db.commit()
    return {"refreshed": len(conns)}


@router.put("/{item_id}/watchlist")
def toggle_watchlist(item_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Item not found")
    item.in_watchlist = not item.in_watchlist
    db.commit()
    return {"in_watchlist": item.in_watchlist}
