from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.library import _serialize_item_summary
from app.services.library_summary_service import load_summary_data
from app.core.database import get_db
from app.models.core import Collection, CollectionItem, LibraryItem, User
from app.services.activity_service import record_activity

router = APIRouter(prefix="/collections", tags=["collections"])


class CreateCollectionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = None
    icon: Optional[str] = None
    is_dynamic: bool = False
    filter_rules: Optional[Dict[str, Any]] = None
    is_favorite: bool = False


class UpdateCollectionRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    is_favorite: Optional[bool] = None
    filter_rules: Optional[Dict[str, Any]] = None


class AddCollectionItemRequest(BaseModel):
    library_item_id: str


class ReorderCollectionRequest(BaseModel):
    item_ids: List[str]


@router.get("")
def list_collections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cols = db.scalars(select(Collection).where(Collection.user_id == user.id).order_by(Collection.name)).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "description": c.description,
            "icon": c.icon,
            "is_dynamic": c.is_dynamic,
            "is_favorite": c.is_favorite,
            "is_demo": c.is_demo,
            "item_count": len(c.items),
        }
        for c in cols
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_collection(
    payload: CreateCollectionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    col = Collection(
        user_id=user.id,
        name=payload.name,
        description=payload.description,
        icon=payload.icon,
        is_dynamic=payload.is_dynamic,
        filter_rules=payload.filter_rules,
        is_favorite=payload.is_favorite,
    )
    db.add(col)
    db.commit()
    return {"id": col.id, "name": col.name}


@router.get("/{col_id}")
def get_collection(col_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    col = db.get(Collection, col_id)
    if not col or col.user_id != user.id:
        raise HTTPException(status_code=404, detail="Collection not found")
    members = col.items
    by_id = {item.id: item for item in db.scalars(select(LibraryItem).where(LibraryItem.id.in_([member.library_item_id for member in members]), LibraryItem.user_id == user.id))}
    library_items = [by_id[member.library_item_id] for member in members if member.library_item_id in by_id]
    related = load_summary_data(db, library_items)
    items = [_serialize_item_summary(db, item, related) for item in library_items]
    return {
        "id": col.id,
        "name": col.name,
        "description": col.description,
        "icon": col.icon,
        "is_dynamic": col.is_dynamic,
        "filter_rules": col.filter_rules,
        "is_favorite": col.is_favorite,
        "items": items,
    }


@router.patch("/{col_id}")
def update_collection(
    col_id: str,
    payload: UpdateCollectionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    col = db.get(Collection, col_id)
    if not col or col.user_id != user.id:
        raise HTTPException(status_code=404, detail="Collection not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(col, k, v)
    db.commit()
    return {"id": col.id, "name": col.name}


@router.delete("/{col_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(col_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    col = db.get(Collection, col_id)
    if not col or col.user_id != user.id:
        raise HTTPException(status_code=404, detail="Collection not found")
    db.delete(col)
    db.commit()


@router.post("/{col_id}/items", status_code=status.HTTP_201_CREATED)
def add_item_to_collection(
    col_id: str,
    payload: AddCollectionItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    col = db.get(Collection, col_id)
    item = db.get(LibraryItem, payload.library_item_id)
    if not col or col.user_id != user.id or not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Collection or item not found")
    existing = db.scalar(
        select(CollectionItem).where(
            CollectionItem.collection_id == col.id,
            CollectionItem.library_item_id == item.id,
        )
    )
    if existing:
        return {"added": False}
    db.add(CollectionItem(collection_id=col.id, library_item_id=item.id, position=len(col.items)))
    record_activity(
        db=db,
        user_id=user.id,
        library_item_id=item.id,
        event_type="collection_updated",
        title=f"Added {item.title} to {col.name}",
        source_provider="manual",
        provenance="manual",
        occurred_at=datetime.now(timezone.utc),
    )
    db.commit()
    return {"added": True}


@router.delete("/{col_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item_from_collection(
    col_id: str,
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    col = db.get(Collection, col_id)
    if not col or col.user_id != user.id:
        raise HTTPException(status_code=404, detail="Collection not found")
    ci = db.scalar(
        select(CollectionItem).where(
            CollectionItem.collection_id == col.id,
            CollectionItem.library_item_id == item_id,
        )
    )
    if ci:
        db.delete(ci)
        db.commit()


@router.put("/{col_id}/reorder")
def reorder_collection(
    col_id: str,
    payload: ReorderCollectionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    col = db.get(Collection, col_id)
    if not col or col.user_id != user.id:
        raise HTTPException(status_code=404, detail="Collection not found")
    pos_map = {item_id: idx for idx, item_id in enumerate(payload.item_ids)}
    for ci in col.items:
        if ci.library_item_id in pos_map:
            ci.position = pos_map[ci.library_item_id]
    db.commit()
    return {"reordered": True}
