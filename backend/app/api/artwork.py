from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.core import LibraryItem, User
from app.services.artwork_service import resolve_artwork_file, save_uploaded_artwork

router = APIRouter(prefix="/artwork", tags=["artwork"])


@router.post("/upload/{item_id}", status_code=status.HTTP_201_CREATED)
async def upload_artwork(
    item_id: str,
    kind: str = Form(default="cover"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")

    content = await file.read()
    try:
        art = save_uploaded_artwork(db, content, kind=kind, library_item_id=item.id, is_primary=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return {"id": art.id, "kind": art.kind, "url": art.url, "source": art.source}


@router.get("/file/{filename}")
def get_artwork_file(filename: str):
    path = resolve_artwork_file(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Artwork not found")
    return FileResponse(path)
