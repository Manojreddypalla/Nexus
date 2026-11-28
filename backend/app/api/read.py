from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.service import compute_continue_reading
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.core import Artwork, LibraryItem, ProviderConnection, ProviderLibrary, Rating, User
from app.models.reading import ReadingSeries
from app.services.reading_service import in_reading_list, reading_states

router = APIRouter(prefix="/read", tags=["reading"])


class ReadingListToggleRequest(BaseModel):
    in_reading_list: bool


@router.get("/libraries")
def list_komga_libraries(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    libs = db.scalars(
        select(ProviderLibrary).join(ProviderConnection)
        .where(ProviderConnection.user_id == user.id, ProviderLibrary.provider_type == "komga", ProviderLibrary.is_hidden.is_(False))
        .order_by(ProviderLibrary.sort_order.asc(), ProviderLibrary.original_name.asc())
    ).all()
    return [
        {
            "id": lib.id,
            "name": lib.display_name or lib.original_name,
            "external_library_id": lib.external_library_id,
        }
        for lib in libs
    ]


@router.get("/continue")
def get_continue_reading(
    limit: int = Query(default=24, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_continue_reading(db, user.id, limit=limit)


@router.get("/series")
def list_reading_series(
    category: str = Query(default="all"),  # all | reading | completed | unread | plan_to_read | recent | added
    provider_library_id: Optional[str] = None,
    media_type: Optional[str] = None,  # manga | comic
    genre: Optional[str] = None,
    status: Optional[str] = None,
    favorite: Optional[bool] = None,
    search: Optional[str] = None,
    sort_by: str = Query(default="title"),  # title | last_read | recently_added | progress | rating | total_books
    sort_dir: str = Query(default="asc"),
    limit: int = Query(default=60, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(LibraryItem).where(
        LibraryItem.user_id == user.id,
        LibraryItem.is_archived.is_(False),
        LibraryItem.media_type.in_(["manga", "comic"]),
    )
    if media_type in ("manga", "comic"):
        stmt = stmt.where(LibraryItem.media_type == media_type)
    if provider_library_id:
        stmt = stmt.where(LibraryItem.provider_library_id == provider_library_id)
    if favorite is True:
        stmt = stmt.where(LibraryItem.is_favorite.is_(True))
    if search:
        stmt = stmt.where(LibraryItem.title.ilike(f"%{search.strip()}%"))

    items = db.scalars(stmt).all()
    if not items:
        return {"total": 0, "items": [], "genres": []}

    item_ids = [it.id for it in items]
    rs_map = {
        r.library_item_id: r
        for r in db.scalars(select(ReadingSeries).where(ReadingSeries.library_item_id.in_(item_ids))).all()
    }
    lib_map = {
        l.id: (l.display_name or l.original_name)
        for l in db.scalars(select(ProviderLibrary).where(ProviderLibrary.provider_type == "komga")).all()
    }
    rating_map = {
        r.library_item_id: r.score
        for r in db.scalars(select(Rating).where(Rating.user_id == user.id, Rating.library_item_id.in_(item_ids))).all()
    }

    cover_map: Dict[str, str] = {}
    for a in db.scalars(select(Artwork).where(Artwork.library_item_id.in_(item_ids), Artwork.kind == "cover")).all():
        if a.library_item_id not in cover_map or a.is_primary:
            cover_map[a.library_item_id] = a.url

    states = reading_states(db, user.id, items)
    available_genres = sorted({g for it in items for g in (it.genres or [])})
    enriched: List[Dict[str, Any]] = []
    for it in items:
        if genre and genre not in (it.genres or []):
            continue
        rs = rs_map.get(it.id)
        state = states[it.id]
        total_books = state["total_books"]
        completed_books = state["completed_books"]
        in_progress_books = state["in_progress_books"]
        latest_read = datetime.fromisoformat(state["last_read_at"]) if state["last_read_at"] else None
        pct = state["completion_percent"]
        reading_status = state["reading_status"]
        if status == "plan_to_read" and not in_reading_list(it):
            continue
        if status and status != "plan_to_read" and (reading_status if status in ("reading", "completed", "unread", "unknown") else it.status) != status:
            continue
        if category in ("reading", "completed", "unread") and reading_status != category:
            continue
        if category == "plan_to_read" and not in_reading_list(it):
            continue
        if category == "recent" and latest_read is None:
            continue

        lib_name = lib_map.get(it.provider_library_id or "") or (rs.komga_library_name if rs else None) or "Komga"
        enriched.append(
            {
                "id": it.id,
                "title": it.title,
                "media_type": it.media_type,
                "status": it.status,
                "reading_status": reading_status,
                "in_reading_list": in_reading_list(it),
                "publication_status": rs.publication_status if rs else None,
                "is_favorite": it.is_favorite,
                "rating": rating_map.get(it.id),
                "genres": it.genres or [],
                "author": it.author,
                "artist": it.artist,
                "publisher": it.publisher,
                "cover_url": cover_map.get(it.id),
                "provider_library_id": it.provider_library_id,
                "library_name": lib_name,
                "total_books": total_books,
                "completed_books": completed_books,
                "in_progress_books": in_progress_books,
                "unread_books": state["unread_books"],
                "unknown_books": state["unknown_books"],
                "total_pages": rs.total_pages if rs else 0,
                "completion_percent": pct,
                "last_read_at": latest_read.isoformat() if latest_read else None,
                "date_created_provider": it.date_created_provider.isoformat() if it.date_created_provider else it.created_at.isoformat(),
                "_sort_last_read": latest_read.timestamp() if latest_read else 0.0,
                "_sort_added": (it.date_created_provider or it.created_at).timestamp(),
            }
        )

    reverse = sort_dir == "desc"
    if category == "recent" and sort_by == "title":
        sort_by = "last_read"
        reverse = True
    elif category == "added" and sort_by == "title":
        sort_by = "recently_added"
        reverse = True

    if sort_by == "last_read":
        enriched.sort(key=lambda x: x["_sort_last_read"], reverse=reverse)
    elif sort_by == "recently_added":
        enriched.sort(key=lambda x: x["_sort_added"], reverse=reverse)
    elif sort_by == "progress":
        enriched.sort(key=lambda x: x["completion_percent"], reverse=reverse)
    elif sort_by == "rating":
        enriched.sort(key=lambda x: x["rating"] if x["rating"] is not None else -1, reverse=reverse)
    elif sort_by == "total_books":
        enriched.sort(key=lambda x: x["total_books"], reverse=reverse)
    else:
        enriched.sort(key=lambda x: x["title"].lower(), reverse=reverse)

    total = len(enriched)
    page_items = enriched[offset : offset + limit]
    for it in page_items:
        it.pop("_sort_last_read", None)
        it.pop("_sort_added", None)

    return {"total": total, "items": page_items, "genres": available_genres}


@router.post("/series/{item_id}/reading-list")
def toggle_reading_list(
    item_id: str,
    payload: ReadingListToggleRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id or item.media_type not in ("manga", "comic"):
        raise HTTPException(status_code=404, detail="Reading series not found")

    item.custom_fields = {**(item.custom_fields or {}), "in_reading_list": payload.in_reading_list}
    db.commit()
    return {"id": item.id, "status": item.status, "in_reading_list": in_reading_list(item)}
