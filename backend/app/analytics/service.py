"""Centralized Analytics Service for Nexus (shared by Web Dashboard, Statistics, Calendar, Details, and Android)."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import ExternalIdentifier, LibraryItem, ProviderConnection, Rating, User
from app.models.gaming import Game, GamingSession
from app.models.provider_gaming import GameProviderOwnership
from app.models.infrastructure import ActivityEvent
from app.models.reading import Book, ReadingProgress, ReadingSeries, ReadingSession
from app.services.reading_service import reading_states
from app.services.activity_service import activity_category
from app.models.watching import Episode, JellyfinQueueItem, Movie, TelevisionSeries, WatchProgress, WatchSession


def compute_continue_reading(db: Session, user_id: str, limit: int = 24) -> List[Dict[str, Any]]:
    """Shared Continue Reading computation used by Read pages and Home dashboard."""
    series_items = db.scalars(
        select(LibraryItem).where(
            LibraryItem.user_id == user_id,
            LibraryItem.is_archived.is_(False),
            LibraryItem.media_type.in_(["manga", "comic"]),
        )
    ).all()
    if not series_items:
        return []

    s_ids = [it.id for it in series_items]
    rs_map = {r.library_item_id: r for r in db.scalars(select(ReadingSeries).where(ReadingSeries.library_item_id.in_(s_ids))).all()}
    books_by_series: Dict[str, List[Book]] = defaultdict(list)
    for b in db.scalars(select(Book).where(Book.series_id.in_(s_ids)).order_by(Book.sort_number.asc())).all():
        books_by_series[b.series_id].append(b)

    rp_map: Dict[str, ReadingProgress] = {}
    for rp in db.scalars(select(ReadingProgress).where(ReadingProgress.user_id == user_id, ReadingProgress.series_id.in_(s_ids))).all():
        rp_map[rp.book_id] = rp

    links = {e.library_item_id: e for e in db.scalars(select(ExternalIdentifier).where(
        ExternalIdentifier.library_item_id.in_(s_ids), ExternalIdentifier.provider_type == "komga"
    ))}
    connections = {c.id: c for c in db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user_id))}
    entries: List[Dict[str, Any]] = []
    for it in series_items:
        books = books_by_series.get(it.id, [])
        if not books:
            continue
        rs = rs_map.get(it.id)

        partial_book = None
        partial_rp = None
        completed_count = 0
        latest_read_dt: Optional[datetime] = None

        for b in books:
            rp = rp_map.get(b.id)
            if not rp:
                continue
            is_comp = rp.local_completed_override if rp.local_completed_override is not None else rp.provider_completed
            page = rp.local_page_override if rp.local_page_override is not None else rp.provider_page
            if rp.provider_last_read_at and (latest_read_dt is None or rp.provider_last_read_at > latest_read_dt):
                latest_read_dt = rp.provider_last_read_at
            if is_comp:
                completed_count += 1
            elif page and page > 0:
                if partial_book is None or (rp.provider_last_read_at and (
                    not partial_rp.provider_last_read_at or rp.provider_last_read_at > partial_rp.provider_last_read_at
                )):
                    partial_book = b
                    partial_rp = rp

        # Find next unread book
        next_unread = None
        deck_id = (it.custom_fields or {}).get("komga_on_deck_book_id")
        for b in sorted(books, key=lambda book: (book.komga_book_id != deck_id, book.sort_number)):
            rp = rp_map.get(b.id)
            is_comp = (rp.local_completed_override if rp.local_completed_override is not None else rp.provider_completed) if rp else False
            page = (rp.local_page_override if rp.local_page_override is not None else rp.provider_page) if rp else 0
            if rp is not None and not is_comp and (not page or page == 0):
                next_unread = b
                break

        # Completed series are excluded from Continue Reading
        if completed_count >= max(len(books), rs.total_books if rs else 0) and len(books) > 0:
            continue

        target_book = partial_book or (next_unread if (completed_count > 0 or it.status == "reading") else None)
        if not target_book:
            continue

        t_rp = partial_rp if partial_book else rp_map.get(target_book.id)
        cur_page = (t_rp.local_page_override if t_rp and t_rp.local_page_override is not None else (t_rp.provider_page if t_rp else 0)) or 0
        total_pages = target_book.page_count or 0
        pct = round((cur_page / total_pages) * 100, 1) if total_pages > 0 and cur_page > 0 else 0.0

        link = links.get(it.id)
        conn = connections.get(link.provider_connection_id) if link else None
        base_url = conn.base_url.rstrip("/") if conn and conn.base_url else None
        entries.append(
            {
                "series_id": it.id,
                "series_title": it.title,
                "media_type": it.media_type,
                "book_id": target_book.id,
                "book_title": target_book.title,
                "book_number": target_book.number,
                "cover_url": target_book.cover_url,
                "current_page": cur_page,
                "total_pages": total_pages,
                "completion_percent": pct,
                "is_partially_read": partial_book is not None,
                "next_unread_book": {
                    "id": next_unread.id,
                    "title": next_unread.title,
                    "number": next_unread.number,
                } if next_unread else None,
                "completed_books": completed_count,
                "total_books": max(len(books), rs.total_books if rs else 0),
                "last_read_at": latest_read_dt.isoformat() if latest_read_dt else None,
                "external_url": link.external_url if link else None,
                "reader_url": f"{base_url}/book/{target_book.komga_book_id}/read" if base_url and target_book.komga_book_id else None,
                "_sort_ts": latest_read_dt.timestamp() if latest_read_dt else 0.0,
            }
        )

    entries.sort(key=lambda e: (e["is_partially_read"], e["_sort_ts"]), reverse=True)
    for e in entries:
        e.pop("_sort_ts", None)
    return entries[:limit]


def get_dashboard_summary(db: Session, user_id: str, activity_days: int = 30) -> Dict[str, Any]:
    items = db.scalars(
        select(LibraryItem).where(LibraryItem.user_id == user_id, LibraryItem.is_archived.is_(False))
    ).all()

    games = [it for it in items if it.media_type == "game"]
    game_ids = [x.id for x in games]
    game_records = {
        g.library_item_id: g
        for g in db.scalars(select(Game).where(Game.library_item_id.in_(game_ids))).all()
    } if game_ids else {}

    total_playtime_seconds = sum(g.effective_playtime_seconds for g in game_records.values())
    steam_playtime_seconds = sum(g.steam_playtime_seconds for g in game_records.values())
    manual_sessions_seconds = sum(g.manual_sessions_seconds for g in game_records.values())
    adjustment_seconds = sum(g.adjustment_seconds for g in game_records.values())

    active_playthroughs = [it for it in games if it.status in ("playing", "replaying")]
    completed_games = [it for it in games if it.status in ("completed", "100_completed")]
    previously_played = [it for it in games if game_records.get(it.id) and game_records[it.id].effective_playtime_seconds > 0]
    epic_known = set(db.scalars(select(GameProviderOwnership.game_id).where(GameProviderOwnership.playtime_seconds.is_not(None))))
    unknown_playtime = {it.id for it in games if it.source == "epic" and it.id not in epic_known and (not game_records.get(it.id) or game_records[it.id].effective_playtime_seconds == 0)}
    unplayed_games = [it for it in games if it.id not in unknown_playtime and (not game_records.get(it.id) or game_records[it.id].effective_playtime_seconds == 0)]

    most_played = sorted(
        [it for it in games if game_records.get(it.id) and game_records[it.id].effective_playtime_seconds > 0],
        key=lambda it: game_records[it.id].effective_playtime_seconds,
        reverse=True,
    )[:5]

    recently_played = sorted(
        [it for it in games if game_records.get(it.id) and game_records[it.id].last_played_at is not None],
        key=lambda it: game_records[it.id].last_played_at.timestamp(),
        reverse=True,
    )[:5]

    # Watching
    movies = [it for it in items if it.media_type == "movie"]
    shows = [it for it in items if it.media_type in ("tv_show", "anime")]
    wps = db.scalars(select(WatchProgress).where(WatchProgress.user_id == user_id)).all()
    wp_map = {w.library_item_id: w for w in wps if not w.episode_id}
    movies_watched = sum(1 for m in movies if wp_map.get(m.id) and wp_map[m.id].is_completed)
    series_completed = sum(1 for s in shows if wp_map.get(s.id) and wp_map[s.id].is_completed)
    episodes_watched = sum(1 for w in wps if w.episode_id and w.is_completed)
    watch_sessions = db.scalars(select(WatchSession).where(WatchSession.user_id == user_id)).all()
    measured_watch = [ws for ws in watch_sessions if not ws.is_estimated]
    estimated_watch = [ws for ws in watch_sessions if ws.is_estimated]
    recorded_watch_seconds = sum(ws.duration_seconds or 0 for ws in measured_watch)
    estimated_watch_seconds = sum(ws.duration_seconds or 0 for ws in estimated_watch)

    # Reading
    manga_list = [it for it in items if it.media_type == "manga"]
    comic_list = [it for it in items if it.media_type == "comic"]
    reading_items = manga_list + comic_list
    reading_ids = [it.id for it in reading_items]
    rs_records = {
        r.library_item_id: r
        for r in db.scalars(select(ReadingSeries).where(ReadingSeries.library_item_id.in_(reading_ids))).all()
    } if reading_ids else {}
    rps = db.scalars(select(ReadingProgress).where(ReadingProgress.user_id == user_id)).all()
    books_completed = sum(
        1 for r in rps if (r.local_completed_override if r.local_completed_override is not None else r.provider_completed)
    )
    reading_sessions = db.scalars(select(ReadingSession).where(ReadingSession.user_id == user_id)).all()
    recorded_reading_seconds = sum(rs.duration_seconds for rs in reading_sessions)
    pages_read = sum(rs.pages_read for rs in reading_sessions)
    states = reading_states(db, user_id, reading_items)
    continue_reading = compute_continue_reading(db, user_id, limit=6)

    conns = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user_id)).all()

    resume_items = db.scalars(
        select(JellyfinQueueItem)
        .where(JellyfinQueueItem.user_id == user_id, JellyfinQueueItem.queue_type == "resume")
        .order_by(JellyfinQueueItem.position_order)
        .limit(6)
    ).all()
    next_up_items = db.scalars(
        select(JellyfinQueueItem)
        .where(JellyfinQueueItem.user_id == user_id, JellyfinQueueItem.queue_type == "next_up")
        .order_by(JellyfinQueueItem.position_order)
        .limit(6)
    ).all()

    # Equivalent date-range recorded activity chart
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=activity_days)
    recent_events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.user_id == user_id,
            ActivityEvent.occurred_at.is_not(None),
            ActivityEvent.occurred_at >= cutoff,
        )
    ).all()
    item_types = {it.id: it.media_type for it in items}
    daily_activity: Dict[str, Dict[str, Any]] = {}
    for ev in recent_events:
        if not ev.occurred_at:
            continue
        dkey = ev.occurred_at.date().isoformat()
        if dkey not in daily_activity:
            daily_activity[dkey] = {"date": dkey, "gaming_minutes": 0, "watching_minutes": 0, "reading_minutes": 0, "events": 0}
        daily_activity[dkey]["events"] += 1
        mins = max(0, ev.duration_seconds or 0) / 60
        cat = activity_category(ev, item_types.get(ev.library_item_id))
        if cat == "gaming":
            daily_activity[dkey]["gaming_minutes"] += mins
        elif cat == "watching":
            daily_activity[dkey]["watching_minutes"] += mins
        elif cat == "reading":
            daily_activity[dkey]["reading_minutes"] += mins

    return {
        "gaming": {
            "total_games": len(games),
            "total_playtime_seconds": total_playtime_seconds,
            "steam_playtime_seconds": steam_playtime_seconds,
            "manual_sessions_seconds": manual_sessions_seconds,
            "adjustment_seconds": adjustment_seconds,
            "currently_playing": len(active_playthroughs),
            "previously_played": len(previously_played),
            "completed": len(completed_games),
            "unplayed": len(unplayed_games),
            "unknown_playtime_games": len(unknown_playtime),
            "backlog": sum(1 for it in games if it.status == "backlog"),
            "most_played": [
                {
                    "id": it.id,
                    "title": it.title,
                    "effective_playtime_seconds": game_records[it.id].effective_playtime_seconds,
                }
                for it in most_played
            ],
            "recently_played": [
                {
                    "id": it.id,
                    "title": it.title,
                    "effective_playtime_seconds": game_records[it.id].effective_playtime_seconds,
                    "last_played_at": game_records[it.id].last_played_at.isoformat(),
                }
                for it in recently_played
            ],
        },
        "watching": {
            "total_movies": len(movies),
            "total_shows": len(shows),
            "movies_watched": movies_watched,
            "movies_unwatched": max(0, len(movies) - movies_watched),
            "series_completed": series_completed,
            "episodes_watched": episodes_watched,
            "continue_watching_count": db.query(JellyfinQueueItem).filter(
                JellyfinQueueItem.user_id == user_id, JellyfinQueueItem.queue_type == "resume"
            ).count(),
            "recorded_watch_seconds": recorded_watch_seconds if measured_watch else None,
            "estimated_watch_seconds": estimated_watch_seconds if estimated_watch else None,
            "continue_watching": [
                {
                    "id": q.library_item_id or q.jellyfin_item_id,
                    "library_item_id": q.library_item_id,
                    "title": q.title,
                    "series_title": q.series_title,
                    "season_number": q.season_number,
                    "episode_number": q.episode_number,
                    "media_type": q.media_type,
                    "completion_percent": q.completion_percent,
                    "position_seconds": q.position_seconds,
                    "runtime_seconds": q.runtime_seconds,
                    "image_url": q.image_url,
                    "external_url": q.external_url,
                }
                for q in resume_items
            ],
            "next_up": [
                {
                    "id": q.library_item_id or q.jellyfin_item_id,
                    "library_item_id": q.library_item_id,
                    "title": q.title,
                    "series_title": q.series_title,
                    "season_number": q.season_number,
                    "episode_number": q.episode_number,
                    "image_url": q.image_url,
                    "external_url": q.external_url,
                }
                for q in next_up_items
            ],
        },
        "reading": {
            "total_series": len(reading_items),
            "total_manga": len(manga_list),
            "total_comics": len(comic_list),
            "total_books": sum(s["total_books"] for s in states.values()),
            "completed_series": sum(s["reading_status"] == "completed" for s in states.values()),
            "currently_reading": sum(s["reading_status"] == "reading" for s in states.values()),
            "books_completed": sum(s["completed_books"] for s in states.values()),
            "unread_books": sum(s["unread_books"] for s in states.values()),
            "unknown_books": sum(s["unknown_books"] for s in states.values()),
            "recorded_reading_seconds": recorded_reading_seconds if reading_sessions else None,
            "pages_read": pages_read if reading_sessions else None,
            "continue_reading": continue_reading,
        },
        "recorded_activity_series": [daily_activity[k] for k in sorted(daily_activity.keys())],
        "providers": [
            {
                "id": c.id,
                "name": c.name,
                "provider_type": c.provider_type,
                "last_sync_at": c.last_sync_at.isoformat() if c.last_sync_at else None,
                "last_sync_status": c.last_sync_status,
                "last_error": c.last_error,
                "is_paused": c.is_paused,
                "is_disconnected": c.is_disconnected,
            }
            for c in conns
        ],
        "favorites_count": sum(1 for it in items if it.is_favorite),
    }


def _resolve_date_bounds(
    year: Optional[int],
    range_preset: str,
    start_date: Optional[str],
    end_date: Optional[str],
) -> tuple[Optional[datetime], Optional[datetime], int]:
    now = datetime.now(timezone.utc)
    target_year = year or now.year

    if range_preset == "7d":
        return now - timedelta(days=7), now + timedelta(days=1), target_year
    if range_preset == "30d":
        return now - timedelta(days=30), now + timedelta(days=1), target_year
    if range_preset == "this_month":
        return datetime(now.year, now.month, 1, tzinfo=timezone.utc), now + timedelta(days=1), now.year
    if range_preset == "all_time":
        return None, None, target_year
    if range_preset == "custom" and start_date and end_date:
        try:
            s_dt = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
            e_dt = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc) + timedelta(days=1)
            return s_dt, e_dt, s_dt.year
        except ValueError:
            pass
    return datetime(target_year, 1, 1, tzinfo=timezone.utc), datetime(target_year + 1, 1, 1, tzinfo=timezone.utc), target_year


def get_detailed_analytics(
    db: Session,
    user_id: str,
    year: Optional[int] = None,
    days: int = 365,
    media_category: Optional[str] = None,
    range_preset: str = "this_year",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    target_year = year or now.year
    year_start = datetime(target_year, 1, 1, tzinfo=timezone.utc)
    year_end = datetime(target_year + 1, 1, 1, tzinfo=timezone.utc)

    item_types = dict(db.execute(select(LibraryItem.id, LibraryItem.media_type).where(LibraryItem.user_id == user_id)).all())
    # Heatmap always reflects the selected calendar year
    heatmap_events = db.scalars(
        select(ActivityEvent).where(
            ActivityEvent.user_id == user_id,
            ActivityEvent.occurred_at.is_not(None),
            ActivityEvent.occurred_at >= year_start,
            ActivityEvent.occurred_at < year_end,
        )
    ).all()

    daily_heatmap: Dict[str, Dict[str, int]] = defaultdict(lambda: {"count": 0, "seconds": 0})
    for ev in heatmap_events:
        if not ev.occurred_at:
            continue
        cat = activity_category(ev, item_types.get(ev.library_item_id))
        is_game, is_watch, is_read = cat == "gaming", cat == "watching", cat == "reading"
        if media_category and cat != media_category:
            continue
        day_key = ev.occurred_at.date().isoformat()
        daily_heatmap[day_key]["count"] += 1
        daily_heatmap[day_key]["seconds"] += ev.duration_seconds or 0

    # Range-filtered events for monthly/yearly activity
    r_start, r_end, _ = _resolve_date_bounds(year, range_preset, start_date, end_date)
    ev_stmt = select(ActivityEvent).where(ActivityEvent.user_id == user_id, ActivityEvent.occurred_at.is_not(None))
    if r_start:
        ev_stmt = ev_stmt.where(ActivityEvent.occurred_at >= r_start)
    if r_end:
        ev_stmt = ev_stmt.where(ActivityEvent.occurred_at < r_end)
    range_events = db.scalars(ev_stmt).all()

    monthly_series: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"gaming_hours": 0.0, "watching_hours": 0.0, "reading_hours": 0.0, "events": 0}
    )
    yearly_series: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"gaming_hours": 0.0, "watching_hours": 0.0, "reading_hours": 0.0, "events": 0}
    )

    for ev in range_events:
        if not ev.occurred_at:
            continue
        cat = activity_category(ev, item_types.get(ev.library_item_id))
        is_game, is_watch, is_read = cat == "gaming", cat == "watching", cat == "reading"
        if media_category and cat != media_category:
            continue
        month_key = ev.occurred_at.strftime("%Y-%m")
        year_key = ev.occurred_at.strftime("%Y")
        dur = ev.duration_seconds or 0
        for bucket in (monthly_series[month_key], yearly_series[year_key]):
            bucket["events"] += 1
            if is_game:
                bucket["gaming_hours"] = bucket["gaming_hours"] + dur / 3600
            elif is_watch:
                bucket["watching_hours"] = bucket["watching_hours"] + dur / 3600
            elif is_read:
                bucket["reading_hours"] = bucket["reading_hours"] + dur / 3600

    items = db.scalars(select(LibraryItem).where(LibraryItem.user_id == user_id, LibraryItem.is_archived.is_(False))).all()
    games = [it for it in items if it.media_type == "game"]
    game_records = {
        g.library_item_id: g
        for g in db.scalars(select(Game).where(Game.library_item_id.in_([x.id for x in games]))).all()
    } if games else {}

    watched_ids = set(db.scalars(select(WatchProgress.library_item_id).where(
        WatchProgress.user_id == user_id,
        (WatchProgress.is_completed.is_(True)) | (WatchProgress.completion_percent > 0),
    )))
    genre_counts: Dict[str, int] = defaultdict(int)
    genre_playtime_seconds: Dict[str, int] = defaultdict(int)
    watch_genre_counts: Dict[str, int] = defaultdict(int)
    read_genre_counts: Dict[str, int] = defaultdict(int)
    author_counts: Dict[str, int] = defaultdict(int)
    source_playtime_seconds: Dict[str, int] = defaultdict(int)
    status_distribution: Dict[str, int] = defaultdict(int)

    for it in items:
        for g in it.genres or []:
            genre_counts[g] += 1
        if it.media_type == "game":
            status_distribution[it.status] += 1
            sec = game_records[it.id].effective_playtime_seconds if it.id in game_records else 0
            source_playtime_seconds[it.source] += sec
            for g in it.genres or []:
                genre_playtime_seconds[g] += sec
        elif it.media_type in ("movie", "tv_show", "anime"):
            if it.id in watched_ids:
                for g in it.genres or []:
                    watch_genre_counts[g] += 1
        elif it.media_type in ("manga", "comic"):
            for g in it.genres or []:
                read_genre_counts[g] += 1
            if it.author and it.is_favorite:
                author_counts[it.author] += 1

    ratings = db.scalars(select(Rating).where(Rating.user_id == user_id)).all()
    avg_rating = round(sum(r.score for r in ratings) / len(ratings), 2) if ratings else None

    session_stmt = select(GamingSession).where(GamingSession.user_id == user_id, GamingSession.is_active.is_(False))
    if r_start:
        session_stmt = session_stmt.where(GamingSession.started_at >= r_start)
    if r_end:
        session_stmt = session_stmt.where(GamingSession.started_at < r_end)
    sessions = db.scalars(session_stmt).all()
    valid_sessions = [s for s in sessions if (s.duration_seconds or 0) > 0]
    avg_session_sec = int(sum(s.duration_seconds for s in valid_sessions) / len(valid_sessions)) if valid_sessions else 0
    longest_session_sec = max((s.duration_seconds for s in valid_sessions), default=0)

    dash = get_dashboard_summary(db, user_id)

    # Reading completion details
    reading_items = [it for it in items if it.media_type in ("manga", "comic")]
    total_books = dash["reading"]["total_books"]
    books_completed = dash["reading"]["books_completed"]
    reading_completion_pct = round((books_completed / total_books) * 100, 1) if total_books > 0 else 0.0

    # Recently read series from ReadingProgress
    r_ids = [it.id for it in reading_items]
    recently_read = []
    if r_ids:
        recent_rps = db.scalars(
            select(ReadingProgress)
            .where(ReadingProgress.user_id == user_id, ReadingProgress.series_id.in_(r_ids), ReadingProgress.provider_last_read_at.is_not(None))
            .order_by(ReadingProgress.provider_last_read_at.desc())
            .limit(10)
        ).all()
        it_map = {it.id: it for it in reading_items}
        seen_series = set()
        for rp in recent_rps:
            if rp.series_id in seen_series:
                continue
            seen_series.add(rp.series_id)
            s_it = it_map.get(rp.series_id)
            if s_it:
                recently_read.append(
                    {
                        "id": s_it.id,
                        "title": s_it.title,
                        "last_read_at": rp.provider_last_read_at.isoformat() if rp.provider_last_read_at else None,
                    }
                )

    return {
        "year": target_year,
        "tracking_started_at": db.get(User, user_id).created_at.date().isoformat(),
        "range_preset": range_preset,
        "heatmap": [{"date": k, **v} for k, v in sorted(daily_heatmap.items())],
        "monthly": [{"month": k, **v} for k, v in sorted(monthly_series.items())],
        "yearly": [{"year": k, **v} for k, v in sorted(yearly_series.items())],
        "library_genre_distribution": [
            {"genre": g, "count": c} for g, c in sorted(genre_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        ],
        "most_played_genres": [
            {"genre": g, "seconds": s} for g, s in sorted(genre_playtime_seconds.items(), key=lambda x: x[1], reverse=True)[:10] if s > 0
        ],
        "most_watched_genres": [
            {"genre": g, "count": c} for g, c in sorted(watch_genre_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        ],
        "reading_genre_distribution": [
            {"genre": g, "count": c} for g, c in sorted(read_genre_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        ],
        "favorite_authors": [
            {"author": a, "count": c} for a, c in sorted(author_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        ],
        "playtime_by_source": [
            {"source": src, "seconds": sec} for src, sec in sorted(source_playtime_seconds.items(), key=lambda x: x[1], reverse=True)
        ],
        "game_status_distribution": [
            {"status": k, "count": v} for k, v in sorted(status_distribution.items(), key=lambda x: x[1], reverse=True)
        ],
        "average_rating": avg_rating,
        "total_items": len(items),
        "favorites_count": dash["favorites_count"],
        "gaming_summary": dash["gaming"],
        "watching_summary": dash["watching"],
        "reading_summary": {
            **dash["reading"],
            "unread_books": dash["reading"]["unread_books"],
            "completion_percent": reading_completion_pct,
            "recently_read": recently_read,
        },
        "gaming_session_stats": {
            "total_recorded_sessions": len(valid_sessions),
            "average_session_seconds": avg_session_sec if valid_sessions else None,
            "longest_session_seconds": longest_session_sec if valid_sessions else None,
        },
        "provenance_note": "Steam lifetime hours are imported aggregates; dated charts & heatmaps only reflect recorded/observed dated events.",
    }
