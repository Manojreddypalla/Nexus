from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.core import (
    Artwork,
    Collection,
    CollectionItem,
    ExternalIdentifier,
    ImportedMetadata,
    LibraryItem,
    LibraryItemTag,
    MetadataOverride,
    Rating,
    Review,
    SuppressedLibraryItem,
    Tag,
    User,
)
from app.models.provider_gaming import GameProviderOwnership
from app.models.gaming import Game, GameInstallation, GamingSession
from app.models.reading import Book, ReadingProgress, ReadingSeries
from app.models.watching import Episode, Movie, Season, TelevisionSeries, WatchProgress
from app.services.activity_service import record_activity
from app.services.playtime_service import recalculate_game_playtime
from app.services.reading_service import in_reading_list, reading_states
from app.services.library_summary_service import SummaryData, load_summary_data
from app.services.library_settings_service import move_game

router = APIRouter(prefix="/library", tags=["library"])


class CreateLibraryItemRequest(BaseModel):
    media_type: str = Field(pattern="^(game|movie|tv_show|anime|manga|comic)$")
    title: str = Field(min_length=1, max_length=255)
    original_title: Optional[str] = None
    description: Optional[str] = None
    release_date: Optional[str] = None
    genres: List[str] = Field(default_factory=list)
    developer: Optional[str] = None
    publisher: Optional[str] = None
    author: Optional[str] = None
    artist: Optional[str] = None
    source: str = "manual"
    status: str = "not_played"
    is_favorite: bool = False
    # Optional type-specific initial fields
    initial_playtime_seconds: int = 0
    runtime_seconds: Optional[int] = None
    director: Optional[str] = None
    total_books: int = 0
    publication_status: Optional[str] = None
    install_path: Optional[str] = None
    executable_path: Optional[str] = None


class UpdateLibraryItemRequest(BaseModel):
    title: Optional[str] = None
    original_title: Optional[str] = None
    description: Optional[str] = None
    release_date: Optional[str] = None
    genres: Optional[List[str]] = None
    developer: Optional[str] = None
    publisher: Optional[str] = None
    author: Optional[str] = None
    artist: Optional[str] = None
    status: Optional[str] = None
    is_favorite: Optional[bool] = None
    is_archived: Optional[bool] = None
    is_hidden: Optional[bool] = None
    custom_fields: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    trailer_url: Optional[str] = None
    purchase_date: Optional[str] = None
    purchase_price: Optional[float] = None
    completion_date: Optional[str] = None


class BulkUpdateRequest(BaseModel):
    item_ids: List[str]
    status: Optional[str] = None
    is_favorite: Optional[bool] = None
    is_archived: Optional[bool] = None
    is_hidden: Optional[bool] = None


class MergeItemsRequest(BaseModel):
    primary_id: str
    duplicate_id: str


class RatingRequest(BaseModel):
    score: float = Field(ge=0.0, le=10.0)


class MoveGameRequest(BaseModel):
    item_id: str
    placement: Literal["top", "bottom", "before", "after", "up", "down"]
    target_id: Optional[str] = None


class ReviewRequest(BaseModel):
    title: Optional[str] = None
    body: str = ""
    notes: Optional[str] = None


def _serialize_item_summary(db: Session, item: LibraryItem, related: Optional[SummaryData] = None) -> Dict[str, Any]:
    related = related if related is not None else load_summary_data(db, [item])
    artworks = related.artworks[item.id]
    cover = next((a.url for a in artworks if a.kind == "cover" and a.is_primary), None) or next((a.url for a in artworks if a.kind == "cover"), None)
    banner = next((a.url for a in artworks if a.kind == "banner" and a.is_primary), None) or next((a.url for a in artworks if a.kind == "banner"), None)
    icon = next((a.url for a in artworks if a.kind == "icon" and a.is_primary), None) or next((a.url for a in artworks if a.kind == "icon"), None)
    rating_obj = related.ratings.get((item.user_id, item.id))

    data: Dict[str, Any] = {
        "id": item.id,
        "media_type": item.media_type,
        "title": item.title,
        "original_title": item.original_title,
        "description": item.description,
        "release_date": item.release_date,
        "genres": item.genres,
        "developer": item.developer,
        "publisher": item.publisher,
        "author": item.author,
        "artist": item.artist,
        "source": item.source,
        "sources": sorted({item.source} | related.sources[item.id]),
        "status": item.status,
        "custom_sort_position": item.custom_sort_position,
        "in_reading_list": in_reading_list(item),
        "is_favorite": item.is_favorite,
        "is_archived": item.is_archived,
        "is_hidden": item.is_hidden,
        "is_available_on_provider": item.is_available_on_provider,
        "provider_library_id": item.provider_library_id,
        "cover_url": cover,
        "banner_url": banner,
        "icon_url": icon,
        "rating": rating_obj.score if rating_obj else None,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }

    if item.media_type == "game":
        g = related.games.get(item.id)
        if g:
            ownerships = related.ownerships[item.id]
            data["game"] = {
                "playtime_available": item.source != "epic" or any(o.playtime_seconds is not None for o in ownerships) or g.effective_playtime_seconds > 0,
                "provider_playtime": [{"provider": o.provider_type, "seconds": o.playtime_seconds, "last_played_at": o.last_played_at.isoformat() if o.last_played_at else None} for o in ownerships],
                "imported_playtime_policy": "largest provider aggregate; provider totals are kept separately",
                "steam_appid": g.steam_appid,
                "effective_playtime_seconds": g.effective_playtime_seconds,
                "steam_playtime_seconds": g.steam_playtime_seconds,
                "manual_sessions_seconds": g.manual_sessions_seconds,
                "adjustment_seconds": g.adjustment_seconds,
                "display_override_seconds": g.display_override_seconds,
                "overlap_flagged": g.overlap_flagged,
                "last_played_at": g.last_played_at.isoformat() if g.last_played_at else None,
                "is_installed": g.is_installed,
                "historical_engagement": "previously_played" if g.effective_playtime_seconds > 0 else "never_played",
                "is_running": item.id in related.active_games,
            }
    elif item.media_type == "movie":
        m = related.movies.get(item.id)
        wp = related.watch_progress.get((item.user_id, item.id))
        data["movie"] = {
            "runtime_seconds": m.runtime_seconds if m else None,
            "director": m.director if m else None,
            "completion_percent": wp.completion_percent if wp else 0.0,
            "is_completed": wp.is_completed if wp else False,
        }
    elif item.media_type in ("tv_show", "anime"):
        tv = related.television.get(item.id)
        wp = related.watch_progress.get((item.user_id, item.id))
        data["tv"] = {
            "is_anime": tv.is_anime if tv else (item.media_type == "anime"),
            "total_seasons": tv.total_seasons if tv else 0,
            "total_episodes": tv.total_episodes if tv else 0,
            "completion_percent": wp.completion_percent if wp else 0.0,
            "is_completed": wp.is_completed if wp else False,
        }
    elif item.media_type in ("manga", "comic"):
        rs = related.reading_series.get(item.id)
        if rs:
            reading_state = related.reading[item.id]
            data["reading"] = {
                **reading_state,
                "media_subtype": rs.media_subtype,
                "publication_status": rs.publication_status,
                "reading_status": reading_state["reading_status"],
                "total_books": rs.total_books,
                "books_completed": reading_state["completed_books"],
                "total_pages": rs.total_pages,
            }
    return data


@router.get("")
def list_library(
    media_type: Optional[str] = None,
    provider_library_id: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = None,
    genre: Optional[str] = None,
    source: Optional[str] = None,
    favorite: Optional[bool] = None,
    archived_only: bool = False,
    played_only: bool = False,
    include_archived: bool = False,
    include_hidden: bool = False,
    sort_by: str = "title",
    sort_dir: str = "asc",
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(LibraryItem).where(LibraryItem.user_id == user.id)
    if media_type:
        stmt = stmt.where(LibraryItem.media_type == media_type)
    if provider_library_id:
        stmt = stmt.where(LibraryItem.provider_library_id == provider_library_id)
    if status_filter:
        stmt = stmt.where(LibraryItem.status == status_filter)
    if source:
        stmt = stmt.where(or_(LibraryItem.source == source, LibraryItem.id.in_(select(ExternalIdentifier.library_item_id).where(ExternalIdentifier.provider_type == source))))
    if favorite is not None:
        stmt = stmt.where(LibraryItem.is_favorite == favorite)
    if archived_only:
        stmt = stmt.where(LibraryItem.is_archived.is_(True))
    elif not include_archived:
        stmt = stmt.where(LibraryItem.is_archived.is_(False))
    if not include_hidden:
        stmt = stmt.where(LibraryItem.is_hidden.is_(False))
    if search:
        stmt = stmt.where(LibraryItem.title.ilike(f"%{search}%"))

    items = db.scalars(stmt).all()
    if genre:
        g_low = genre.lower()
        items = [it for it in items if any(g_low == x.lower() for x in (it.genres or []))]

    related = load_summary_data(db, items)
    serialized = [_serialize_item_summary(db, it, related) for it in items]
    if played_only:
        serialized = [x for x in serialized if (x.get("game") or {}).get("effective_playtime_seconds", 0) > 0]

    reverse = sort_dir.lower() == "desc"
    if sort_by == "custom":
        positions = {item.id: item.custom_sort_position for item in items}
        serialized.sort(key=lambda value: (positions[value["id"]] is None, positions[value["id"]] or 0, value["title"].casefold(), value["id"]))
    elif sort_by == "playtime":
        serialized.sort(key=lambda x: (x.get("game") or {}).get("effective_playtime_seconds", 0), reverse=reverse)
    elif sort_by == "last_played":
        serialized.sort(key=lambda x: (x.get("game") or {}).get("last_played_at") or "", reverse=reverse)
    elif sort_by == "rating":
        serialized.sort(key=lambda x: x.get("rating") or 0.0, reverse=reverse)
    elif sort_by == "release_date":
        serialized.sort(key=lambda x: x.get("release_date") or "", reverse=reverse)
    elif sort_by == "status":
        status_order = {"playing": 0, "watching": 0, "reading": 0, "replaying": 1,
                        "100_completed": 2, "completed": 3, "unspecified": 4,
                        "on_hold": 5, "dropped": 6, "backlog": 7, "plan_to_read": 7,
                        "plan_to_watch": 7, "wishlist": 8, "not_played": 9, "not_started": 9}
        serialized.sort(key=lambda x: (status_order.get(x["status"], 10), x["title"].casefold()), reverse=reverse)
    else:
        serialized.sort(key=lambda x: (x.get("title") or "").lower(), reverse=reverse)

    total = len(serialized)
    return {"total": total, "items": serialized[offset : offset + limit]}


@router.post("/order")
def reorder_game(payload: MoveGameRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        order = move_game(db, user.id, payload.item_id, payload.placement, payload.target_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"order": order}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_library_item(
    payload: CreateLibraryItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = LibraryItem(
        user_id=user.id,
        media_type=payload.media_type,
        title=payload.title,
        original_title=payload.original_title,
        description=payload.description,
        release_date=payload.release_date,
        genres=payload.genres,
        developer=payload.developer,
        publisher=payload.publisher,
        author=payload.author,
        artist=payload.artist,
        source=payload.source,
        status=payload.status,
        is_favorite=payload.is_favorite,
        is_demo=False,
    )
    db.add(item)
    db.flush()

    if payload.media_type == "game":
        game = Game(
            library_item_id=item.id,
            adjustment_seconds=max(0, payload.initial_playtime_seconds),
            effective_playtime_seconds=max(0, payload.initial_playtime_seconds),
            is_installed=bool(payload.install_path or payload.executable_path),
        )
        db.add(game)
        db.flush()
        if payload.initial_playtime_seconds > 0:
            from app.services.playtime_service import add_playtime_adjustment
            add_playtime_adjustment(db, game, user.id, payload.initial_playtime_seconds, "Initial manual playtime")
        if payload.install_path or payload.executable_path:
            db.add(
                GameInstallation(
                    game_id=item.id,
                    install_path=payload.install_path,
                    executable_path=payload.executable_path,
                )
            )
    elif payload.media_type == "movie":
        db.add(Movie(library_item_id=item.id, runtime_seconds=payload.runtime_seconds, director=payload.director))
    elif payload.media_type in ("tv_show", "anime"):
        db.add(TelevisionSeries(library_item_id=item.id, is_anime=(payload.media_type == "anime"), episode_runtime_seconds=payload.runtime_seconds))
    elif payload.media_type in ("manga", "comic"):
        db.add(
            ReadingSeries(
                library_item_id=item.id,
                media_subtype=payload.media_type,
                total_books=payload.total_books,
                publication_status=payload.publication_status,
                reading_status=payload.status if payload.status in ("plan_to_read", "reading", "completed", "on_hold", "dropped", "rereading") else "plan_to_read",
            )
        )

    record_activity(
        db=db,
        user_id=user.id,
        library_item_id=item.id,
        event_type="game_added" if payload.media_type == "game" else "media_added",
        title=f"Added {item.title} to library",
        source_provider="manual",
        provenance="manual",
        occurred_at=datetime.now(timezone.utc),
    )
    db.commit()
    return _serialize_item_summary(db, item)


@router.get("/{item_id}")
def get_library_item(
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")

    result = _serialize_item_summary(db, item)
    result["custom_fields"] = item.custom_fields
    result["in_watchlist"] = item.in_watchlist
    result["provider_is_favorite"] = item.provider_is_favorite
    result["community_rating"] = item.community_rating
    result["critic_rating"] = item.critic_rating
    result["official_rating"] = item.official_rating
    result["tagline"] = item.tagline
    result["studios"] = item.studios
    result["external_provider_ids"] = item.external_provider_ids
    result["artworks"] = [
        {"id": a.id, "kind": a.kind, "source": a.source, "url": a.url, "is_primary": a.is_primary}
        for a in db.scalars(select(Artwork).where(Artwork.library_item_id == item.id)).all()
    ]
    result["tags"] = [
        t.tag.name
        for t in db.scalars(select(LibraryItemTag).where(LibraryItemTag.library_item_id == item.id)).all()
        if t.tag
    ]
    review = db.scalar(select(Review).where(Review.library_item_id == item.id, Review.user_id == user.id))
    result["review"] = {"title": review.title, "body": review.body, "notes": review.notes} if review else None
    result["overrides"] = [o.field_name for o in db.scalars(select(MetadataOverride).where(MetadataOverride.library_item_id == item.id)).all()]
    result["external_identifiers"] = [
        {"provider_type": e.provider_type, "external_id": e.external_id, "external_url": e.external_url}
        for e in db.scalars(select(ExternalIdentifier).where(ExternalIdentifier.library_item_id == item.id)).all()
    ]
    col_links = db.scalars(select(CollectionItem).where(CollectionItem.library_item_id == item.id)).all()
    result["collections"] = [
        {"id": c.id, "name": c.name}
        for cl in col_links
        if (c := db.get(Collection, cl.collection_id)) is not None
    ]

    if item.media_type == "game":
        g = db.get(Game, item.id)
        if g:
            result["game_details"] = {
                "provider_ownerships": [{"provider": o.provider_type, "external_id": o.external_id, "playtime_seconds": o.playtime_seconds,
                    "acquired_at": o.acquired_at.isoformat() if o.acquired_at else None, "metadata": o.metadata_json}
                    for o in db.scalars(select(GameProviderOwnership).where(GameProviderOwnership.game_id == item.id))],
                "steam_appid": g.steam_appid,
                "steam_playtime_seconds": g.steam_playtime_seconds,
                "steam_recent_2w_seconds": g.steam_recent_2w_seconds,
                "manual_sessions_seconds": g.manual_sessions_seconds,
                "adjustment_seconds": g.adjustment_seconds,
                "display_override_seconds": g.display_override_seconds,
                "effective_playtime_seconds": g.effective_playtime_seconds,
                "overlap_flagged": g.overlap_flagged,
                "overlap_note": g.overlap_note,
                "first_played_at": g.first_played_at.isoformat() if g.first_played_at else None,
                "last_played_at": g.last_played_at.isoformat() if g.last_played_at else None,
                "completion_date": g.completion_date,
                "purchase_date": g.purchase_date,
                "purchase_price": g.purchase_price,
                "trailer_url": g.trailer_url,
                "installations": [
                    {
                        "id": inst.id,
                        "label": inst.label,
                        "install_path": inst.install_path,
                        "executable_path": inst.executable_path,
                        "launch_args": inst.launch_args,
                        "platform": inst.platform,
                        "storage_location": inst.storage_location,
                    }
                    for inst in g.installations
                ],
                "sessions": [
                    {
                        "id": s.id,
                        "started_at": s.started_at.isoformat(),
                        "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                        "duration_seconds": s.duration_seconds,
                        "source": s.source,
                        "is_active": s.is_active,
                        "overlaps_steam": s.overlaps_steam,
                        "notes": s.notes,
                    }
                    for s in g.sessions
                ],
                "adjustments": [
                    {
                        "id": a.id,
                        "delta_seconds": a.delta_seconds,
                        "reason": a.reason,
                        "created_at": a.created_at.isoformat(),
                    }
                    for a in g.adjustments
                ],
                "achievements": [
                    {
                        "id": ach.id,
                        "name": ach.name,
                        "description": ach.description,
                        "is_unlocked": ach.is_unlocked,
                        "global_percent": ach.global_percent,
                    }
                    for ach in g.achievements
                ],
            }
    elif item.media_type == "movie":
        m = db.get(Movie, item.id)
        if m:
            result["media_info"] = m.media_info_json
            result["director"] = m.director
            result["cast_list"] = m.cast_list
    elif item.media_type in ("tv_show", "anime"):
        seasons = db.scalars(select(Season).where(Season.series_id == item.id).order_by(Season.season_number)).all()
        result["seasons"] = [
            {
                "id": s.id,
                "season_number": s.season_number,
                "title": s.title,
                "overview": s.overview,
                "episodes": [
                    {
                        "id": ep.id,
                        "episode_number": ep.episode_number,
                        "title": ep.title,
                        "overview": ep.overview,
                        "runtime_seconds": ep.runtime_seconds,
                        "air_date": ep.air_date,
                        "is_played": ep.is_played,
                        "position_seconds": ep.position_seconds,
                        "completion_percent": ep.completion_percent,
                        "last_played_at": ep.last_played_at.isoformat() if ep.last_played_at else None,
                        "media_info": ep.media_info_json,
                    }
                    for ep in db.scalars(select(Episode).where(Episode.season_id == s.id).order_by(Episode.episode_number)).all()
                ],
            }
            for s in seasons
        ]
    elif item.media_type in ("manga", "comic"):
        rs = db.get(ReadingSeries, item.id)
        if rs:
            books = db.scalars(select(Book).where(Book.series_id == item.id).order_by(Book.sort_number)).all()
            rps = {
                rp.book_id: rp
                for rp in db.scalars(select(ReadingProgress).where(ReadingProgress.series_id == item.id)).all()
                if rp.book_id
            }
            result["books"] = [
                {
                    "id": b.id,
                    "number": b.number,
                    "title": b.title,
                    "volume_label": b.volume_label,
                    "page_count": b.page_count,
                    "cover_url": b.cover_url,
                    "progress_known": b.id in rps,
                    "completed": (
                        rps[b.id].local_completed_override
                        if b.id in rps and rps[b.id].local_completed_override is not None
                        else (rps[b.id].provider_completed if b.id in rps else False)
                    ),
                    "current_page": (
                        rps[b.id].local_page_override
                        if b.id in rps and rps[b.id].local_page_override is not None
                        else (rps[b.id].provider_page if b.id in rps else 0)
                    ),
                }
                for b in books
            ]
            result["reading_sessions"] = [
                {
                    "id": s.id,
                    "started_at": s.started_at.isoformat(),
                    "duration_seconds": s.duration_seconds,
                    "pages_read": s.pages_read,
                    "chapters_read": s.chapters_read,
                    "notes": s.notes,
                }
                for s in rs.sessions
            ]

    return result


@router.patch("/{item_id}")
def update_library_item(
    item_id: str,
    payload: UpdateLibraryItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")

    override_fields = {"title", "original_title", "description", "release_date", "genres", "developer", "publisher", "author", "artist", "status"}
    updates = payload.model_dump(exclude_unset=True)

    for field, value in updates.items():
        if field == "tags" and value is not None:
            db.query(LibraryItemTag).filter(LibraryItemTag.library_item_id == item.id).delete()
            for t_name in value:
                tag = db.scalar(select(Tag).where(Tag.user_id == user.id, Tag.name == t_name))
                if not tag:
                    tag = Tag(user_id=user.id, name=t_name)
                    db.add(tag)
                    db.flush()
                db.add(LibraryItemTag(library_item_id=item.id, tag_id=tag.id))
            continue

        if field in ("trailer_url", "purchase_date", "purchase_price", "completion_date") and item.media_type == "game":
            g = db.get(Game, item.id)
            if g:
                setattr(g, field, value)
            continue

        if hasattr(item, field):
            setattr(item, field, value)
            if field in override_fields:
                ov = db.scalar(
                    select(MetadataOverride).where(
                        MetadataOverride.library_item_id == item.id,
                        MetadataOverride.field_name == field,
                    )
                )
                if ov:
                    ov.value_json = value
                else:
                    db.add(MetadataOverride(library_item_id=item.id, field_name=field, value_json=value))

    if payload.status == "completed" and item.media_type == "game":
        record_activity(
            db=db,
            user_id=user.id,
            library_item_id=item.id,
            event_type="game_completed",
            title=f"Completed {item.title}",
            source_provider="manual",
            provenance="manual",
            occurred_at=datetime.now(timezone.utc),
        )

    db.commit()
    return _serialize_item_summary(db, item)


@router.post("/{item_id}/restore-field")
def restore_metadata_field(
    item_id: str,
    field_name: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")

    ov = db.scalar(
        select(MetadataOverride).where(
            MetadataOverride.library_item_id == item.id,
            MetadataOverride.field_name == field_name,
        )
    )
    if ov:
        db.delete(ov)

    imp = db.scalar(select(ImportedMetadata).where(ImportedMetadata.library_item_id == item.id))
    if imp and field_name in imp.data_json and hasattr(item, field_name):
        setattr(item, field_name, imp.data_json[field_name])

    db.commit()
    return _serialize_item_summary(db, item)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_library_item(
    item_id: str,
    suppress: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")
    if suppress:
        for ext in db.scalars(select(ExternalIdentifier).where(ExternalIdentifier.library_item_id == item.id)).all():
            if ext.provider_connection_id:
                existing_sup = db.scalar(
                    select(SuppressedLibraryItem).where(
                        SuppressedLibraryItem.provider_connection_id == ext.provider_connection_id,
                        SuppressedLibraryItem.external_id == ext.external_id,
                    )
                )
                if not existing_sup:
                    db.add(SuppressedLibraryItem(provider_connection_id=ext.provider_connection_id, external_id=ext.external_id))
    db.delete(item)
    db.commit()


@router.post("/bulk-update")
def bulk_update(
    payload: BulkUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = db.scalars(
        select(LibraryItem).where(LibraryItem.user_id == user.id, LibraryItem.id.in_(payload.item_ids))
    ).all()
    for it in items:
        if payload.status is not None:
            it.status = payload.status
        if payload.is_favorite is not None:
            it.is_favorite = payload.is_favorite
        if payload.is_archived is not None:
            it.is_archived = payload.is_archived
        if payload.is_hidden is not None:
            it.is_hidden = payload.is_hidden
    db.commit()
    return {"updated": len(items)}


@router.post("/merge")
def merge_items(
    payload: MergeItemsRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    primary = db.get(LibraryItem, payload.primary_id)
    dup = db.get(LibraryItem, payload.duplicate_id)
    if not primary or not dup or primary.user_id != user.id or dup.user_id != user.id:
        raise HTTPException(status_code=404, detail="Items not found")
    if primary.id == dup.id:
        raise HTTPException(status_code=400, detail="Cannot merge item with itself")

    # Move external identifiers and installations
    for ext in db.scalars(select(ExternalIdentifier).where(ExternalIdentifier.library_item_id == dup.id)).all():
        ext.library_item_id = primary.id
    if primary.media_type == "game" and dup.media_type == "game":
        pg = db.get(Game, primary.id)
        dg = db.get(Game, dup.id)
        if pg and dg:
            for owned in db.scalars(select(GameProviderOwnership).where(GameProviderOwnership.game_id == dup.id)):
                owned.game_id = primary.id
            for inst in dg.installations:
                inst.game_id = pg.library_item_id
            for sess in dg.sessions:
                sess.game_id = pg.library_item_id
            for adj in dg.adjustments:
                adj.game_id = pg.library_item_id
            if dg.steam_appid and not pg.steam_appid:
                pg.steam_appid = dg.steam_appid
                pg.steam_playtime_seconds = dg.steam_playtime_seconds
            db.flush()
            recalculate_game_playtime(db, pg)

    db.delete(dup)
    db.commit()
    return _serialize_item_summary(db, primary)


@router.put("/{item_id}/rating")
def set_rating(
    item_id: str,
    payload: RatingRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")
    rating = db.scalar(select(Rating).where(Rating.library_item_id == item.id, Rating.user_id == user.id))
    if rating:
        rating.score = payload.score
    else:
        rating = Rating(user_id=user.id, library_item_id=item.id, score=payload.score)
        db.add(rating)
    record_activity(
        db=db,
        user_id=user.id,
        library_item_id=item.id,
        event_type="rating_submitted",
        title=f"Rated {item.title} {payload.score}/10",
        source_provider="manual",
        provenance="manual",
        occurred_at=datetime.now(timezone.utc),
    )
    db.commit()
    return {"score": rating.score}


@router.put("/{item_id}/review")
def set_review(
    item_id: str,
    payload: ReviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")
    rev = db.scalar(select(Review).where(Review.library_item_id == item.id, Review.user_id == user.id))
    if rev:
        rev.title = payload.title
        rev.body = payload.body
        rev.notes = payload.notes
    else:
        rev = Review(user_id=user.id, library_item_id=item.id, title=payload.title, body=payload.body, notes=payload.notes)
        db.add(rev)
    record_activity(
        db=db,
        user_id=user.id,
        library_item_id=item.id,
        event_type="review_written",
        title=f"Wrote a review for {item.title}",
        source_provider="manual",
        provenance="manual",
        occurred_at=datetime.now(timezone.utc),
    )
    db.commit()
    return {"title": rev.title, "body": rev.body, "notes": rev.notes}
