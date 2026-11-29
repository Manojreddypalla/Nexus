import json
import httpx
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import decrypt_secret, validate_service_url
from app.models.core import Artwork, LibraryItem, ProviderConnection, User
from app.providers.jellyfin import JellyfinProvider
from app.providers.komga import KomgaProvider
from app.services.artwork_service import resolve_artwork_file, save_uploaded_artwork
from app.services.image_cache_service import image_cache, image_response, provider_image_key

router = APIRouter(prefix="/artwork", tags=["artwork"])


@router.get("/komga/{conn_id}/{resource}/{external_id}")
async def proxy_komga_image(conn_id: str, resource: str, external_id: str, request: Request, db: Session = Depends(get_db)):
    if resource not in ("series", "books"):
        raise HTTPException(status_code=404, detail="Image not found")
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.provider_type != "komga" or conn.is_disconnected:
        raise HTTPException(status_code=404, detail="Provider not found")
    async def fetch():
        creds = json.loads(decrypt_secret(conn.encrypted_credentials) or "{}")
        if not creds:
            raise HTTPException(status_code=502, detail="Komga credentials could not be loaded; check the server credential encryption configuration")
        provider = KomgaProvider(base_url=conn.base_url, credentials=creds)
        try:
            async with httpx.AsyncClient(headers={**provider._headers(), "Accept": "image/*"}, timeout=15) as client:
                response = await client.get(f"{provider.base_url}/api/v1/{resource}/{external_id}/thumbnail")
                response.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(status_code=502, detail="Komga artwork is temporarily unavailable")
        media_type = response.headers.get("content-type", "image/jpeg")
        if not media_type.startswith("image/"):
            raise HTTPException(status_code=502, detail="Komga did not return artwork")
        return response.content, media_type
    image = await image_cache.get_or_fetch(provider_image_key(conn, resource, external_id), fetch)
    return image_response(image, request)


class ArtworkUrlRequest(BaseModel):
    kind: str = "cover"
    url: str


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


@router.post("/url/{item_id}", status_code=status.HTTP_201_CREATED)
def set_artwork_url(
    item_id: str,
    payload: ArtworkUrlRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")
    try:
        clean_url = validate_service_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.kind != "screenshot":
        db.execute(
            update(Artwork)
            .where(Artwork.library_item_id == item.id, Artwork.kind == payload.kind)
            .values(is_primary=False)
        )
    art = Artwork(
        library_item_id=item.id,
        kind=payload.kind,
        source="local_upload",
        url=clean_url,
        is_primary=True,
    )
    db.add(art)
    db.commit()
    return {"id": art.id, "kind": art.kind, "url": art.url, "source": art.source}


@router.post("/reset/{item_id}")
def reset_artwork_to_provider(
    item_id: str,
    kind: str = Query(default="cover"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Library item not found")
    db.execute(
        delete(Artwork).where(
            Artwork.library_item_id == item.id,
            Artwork.kind == kind,
            Artwork.source == "local_upload",
        )
    )
    db.execute(
        update(Artwork)
        .where(Artwork.library_item_id == item.id, Artwork.kind == kind, Artwork.source == "provider_url")
        .values(is_primary=True)
    )
    db.commit()
    return {"reset": True}


@router.delete("/{artwork_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_artwork(
    artwork_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    art = db.get(Artwork, artwork_id)
    if not art:
        raise HTTPException(status_code=404, detail="Artwork not found")
    if art.library_item_id:
        item = db.get(LibraryItem, art.library_item_id)
        if not item or item.user_id != user.id:
            raise HTTPException(status_code=404, detail="Artwork not found")
    db.delete(art)
    db.commit()


@router.get("/file/{filename}")
def get_artwork_file(filename: str):
    path = resolve_artwork_file(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Artwork not found")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/jellyfin/{conn_id}/{jf_item_id}")
async def proxy_jellyfin_image(
    conn_id: str,
    jf_item_id: str,
    request: Request,
    kind: str = Query(default="Primary"),
    max_width: int = Query(default=600, ge=100, le=1920),
    db: Session = Depends(get_db),
):
    """Server-side proxy for Jellyfin artwork so access tokens are never exposed in browser URLs."""
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.provider_type != "jellyfin" or conn.is_disconnected:
        raise HTTPException(status_code=404, detail="Provider not found")
    async def fetch():
        creds = json.loads(decrypt_secret(conn.encrypted_credentials) or "{}") if conn.encrypted_credentials else {}
        jf = JellyfinProvider(base_url=conn.base_url, credentials=creds, config=conn.config_json)
        return await jf.fetch_image(jf_item_id, kind=kind, max_width=max_width)
    img = await image_cache.get_or_fetch(provider_image_key(conn, jf_item_id, kind, max_width), fetch)
    if not img:
        raise HTTPException(status_code=404, detail="Image not found")
    return image_response(img, request)
