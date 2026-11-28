from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.core import LibraryItem, ProviderConnection, Rating, User
from app.models.gaming import Game, GamingSession
from app.models.infrastructure import ActivityEvent
from app.models.reading import ReadingProgress, ReadingSeries, ReadingSession
from app.models.watching import Movie, TelevisionSeries, WatchProgress, WatchSession

router = APIRouter(tags=["analytics"])


@router.get("/activity")
def get_activity_timeline(
    media_type: Optional[str] = None,
    source_provider: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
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
                "source_provider": ev.source_provider,
                "provenance": ev.provenance,
                "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
                "duration_seconds": ev.duration_seconds,
                "progress_info": ev.progress_info,
                "is_demo": ev.is_demo,
                "item": {"id": item.id, "title": item.title, "media_type": item.media_type} if item else None,
            }
        )
    return result


@router.get("/analytics/dashboard")
def get_dashboard_analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.scalars(
        select(LibraryItem).where(LibraryItem.user_id == user.id, LibraryItem.is_archived.is_(False))
    ).all()
    items_map = {it.id: it for it in items}

    # Gaming
    games = [it for it in items if it.media_type == "game"]
    game_records = {g.library_item_id: g for g in db.scalars(select(Game).where(Game.library_item_id.in_([x.id for x in games]))).all()} if games else {}
    total_playtime_seconds = sum(g.effective_playtime_seconds for g in game_records.values())
    playing_games = [it for it in games if it.status in ("playing", "replaying")]
    completed_games = [it for it in games if it.status in ("completed", "100_completed")]
    unplayed_games = [it for it in games if it.status == "not_played" or (game_records.get(it.id) and game_records[it.id].effective_playtime_seconds == 0)]

    most_played = sorted(
        games,
        key=lambda it: game_records.get(it.id).effective_playtime_seconds if game_records.get(it.id) else 0,
        reverse=True,
    )[:5]

    # Watching (Jellyfin / manual)
    movies = [it for it in items if it.media_type == "movie"]
    shows = [it for it in items if it.media_type in ("tv_show", "anime")]
    wps = db.scalars(select(WatchProgress).where(WatchProgress.user_id == user.id)).all()
    wp_map = {w.library_item_id: w for w in wps if not w.episode_id}
    movies_watched = sum(1 for m in movies if wp_map.get(m.id) and wp_map[m.id].is_completed)
    watch_sessions = db.scalars(select(WatchSession).where(WatchSession.user_id == user.id)).all()
    recorded_watch_seconds = sum(ws.duration_seconds for ws in watch_sessions if not ws.is_estimated)
    estimated_watch_seconds = sum(ws.duration_seconds for ws in watch_sessions if ws.is_estimated)

    # Reading (Komga / manual)
    manga_list = [it for it in items if it.media_type == "manga"]
    comic_list = [it for it in items if it.media_type == "comic"]
    rs_records = {r.library_item_id: r for r in db.scalars(select(ReadingSeries)).all()}
    rps = db.scalars(select(ReadingProgress).where(ReadingProgress.user_id == user.id)).all()
    books_completed = sum(1 for r in rps if (r.local_completed_override if r.local_completed_override is not None else r.provider_completed))
    reading_sessions = db.scalars(select(ReadingSession).where(ReadingSession.user_id == user.id)).all()
    recorded_reading_seconds = sum(rs.duration_seconds for rs in reading_sessions)
    pages_read = sum(rs.pages_read for rs in reading_sessions)

    # Providers
    conns = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id)).all()

    return {
        "gaming": {
            "total_games": len(games),
            "total_playtime_seconds": total_playtime_seconds,
            "currently_playing": len(playing_games),
            "completed": len(completed_games),
            "unplayed": len(unplayed_games),
            "most_played": [
                {
                    "id": it.id,
                    "title": it.title,
                    "effective_playtime_seconds": game_records[it.id].effective_playtime_seconds if it.id in game_records else 0,
                }
                for it in most_played
            ],
        },
        "watching": {
            "total_movies": len(movies),
            "total_shows": len(shows),
            "movies_watched": movies_watched,
            "recorded_watch_seconds": recorded_watch_seconds,
            "estimated_watch_seconds": estimated_watch_seconds,
            "continue_watching": [
                {"id": it.id, "title": it.title, "media_type": it.media_type, "completion_percent": wp_map[it.id].completion_percent}
                for it in (movies + shows)
                if it.id in wp_map and 0 < wp_map[it.id].completion_percent < 100
            ][:5],
        },
        "reading": {
            "total_manga": len(manga_list),
            "total_comics": len(comic_list),
            "total_books": sum(rs_records[it.id].total_books for it in (manga_list + comic_list) if it.id in rs_records),
            "completed_series": sum(1 for it in (manga_list + comic_list) if it.status == "completed"),
            "currently_reading": sum(1 for it in (manga_list + comic_list) if it.status == "reading"),
            "books_completed": books_completed,
            "recorded_reading_seconds": recorded_reading_seconds,
            "pages_read": pages_read,
        },
        "providers": [
            {
                "id": c.id,
                "name": c.name,
                "provider_type": c.provider_type,
                "last_sync_at": c.last_sync_at.isoformat() if c.last_sync_at else None,
                "last_sync_status": c.last_sync_status,
                "is_disconnected": c.is_disconnected,
            }
            for c in conns
        ],
        "favorites_count": sum(1 for it in items if it.is_favorite),
    }


@router.get("/analytics/overview")
def get_detailed_analytics(
    days: int = Query(default=365, ge=7, le=1095),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Detailed analytics with daily heatmap, monthly breakdown, genre stats, and honest provenance."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.user_id == user.id,
            ActivityEvent.occurred_at.is_not(None),
            ActivityEvent.occurred_at >= cutoff,
        )
    ).all()

    daily_heatmap: dict[str, dict[str, int]] = defaultdict(lambda: {"count": 0, "seconds": 0})
    monthly_series: dict[str, dict[str, int]] = defaultdict(lambda: {"gaming_hours": 0, "watching_hours": 0, "reading_hours": 0, "events": 0})

    for ev in events:
        if not ev.occurred_at:
            continue
        day_key = ev.occurred_at.date().isoformat()
        month_key = ev.occurred_at.strftime("%Y-%m")
        dur = ev.duration_seconds or 0
        daily_heatmap[day_key]["count"] += 1
        daily_heatmap[day_key]["seconds"] += dur
        monthly_series[month_key]["events"] += 1
        if "game" in ev.event_type:
            monthly_series[month_key]["gaming_hours"] += round(dur / 3600, 2)
        elif "movie" in ev.event_type or "episode" in ev.event_type:
            monthly_series[month_key]["watching_hours"] += round(dur / 3600, 2)
        elif "read" in ev.event_type or "manga" in ev.event_type:
            monthly_series[month_key]["reading_hours"] += round(dur / 3600, 2)

    items = db.scalars(select(LibraryItem).where(LibraryItem.user_id == user.id, LibraryItem.is_archived.is_(False))).all()
    genre_counts: dict[str, int] = defaultdict(int)
    for it in items:
        for g in it.genres or []:
            genre_counts[g] += 1

    ratings = db.scalars(select(Rating).where(Rating.user_id == user.id)).all()
    avg_rating = round(sum(r.score for r in ratings) / len(ratings), 2) if ratings else None

    sessions = db.scalars(select(GamingSession).where(GamingSession.user_id == user.id, GamingSession.is_active.is_(False))).all()
    avg_session_sec = int(sum(s.duration_seconds for s in sessions) / len(sessions)) if sessions else 0
    longest_session_sec = max((s.duration_seconds for s in sessions), default=0)

    return {
        "heatmap": [{"date": k, **v} for k, v in sorted(daily_heatmap.items())],
        "monthly": [{"month": k, **v} for k, v in sorted(monthly_series.items())],
        "top_genres": [{"genre": g, "count": c} for g, c in sorted(genre_counts.items(), key=lambda x: x[1], reverse=True)[:10]],
        "average_rating": avg_rating,
        "gaming_session_stats": {
            "total_recorded_sessions": len(sessions),
            "average_session_seconds": avg_session_sec,
            "longest_session_seconds": longest_session_sec,
        },
        "provenance_note": "Lifetime Steam hours are imported aggregates; watch runtime may include estimates; Nexus never fabricates historical timestamps.",
    }
