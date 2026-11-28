import io
import uuid
from pathlib import Path
from typing import Optional

from PIL import Image, UnidentifiedImageError
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.core import Artwork

MAX_ARTWORK_BYTES = 15 * 1024 * 1024  # 15 MB
ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}
ALLOWED_KINDS = {"cover", "banner", "logo", "icon", "screenshot"}


def save_uploaded_artwork(
    db: Session,
    file_bytes: bytes,
    kind: str,
    library_item_id: Optional[str] = None,
    collection_id: Optional[str] = None,
    is_primary: bool = True,
) -> Artwork:
    if kind not in ALLOWED_KINDS:
        raise ValueError(f"Invalid artwork kind: {kind}")
    if len(file_bytes) == 0:
        raise ValueError("Uploaded file is empty")
    if len(file_bytes) > MAX_ARTWORK_BYTES:
        raise ValueError("Artwork exceeds 15MB limit")

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            img_format = (img.format or "").upper()
            img.verify()
    except (UnidentifiedImageError, Exception) as exc:
        raise ValueError("Uploaded file is not a valid image") from exc

    if img_format not in ALLOWED_FORMATS:
        raise ValueError(f"Unsupported image format: {img_format}")

    ext = ALLOWED_FORMATS[img_format]
    filename = f"{uuid.uuid4()}{ext}"
    settings = get_settings()
    artwork_dir = settings.storage_path / "artwork"
    artwork_dir.mkdir(parents=True, exist_ok=True)
    target_path = artwork_dir / filename
    target_path.write_bytes(file_bytes)

    if is_primary and library_item_id and kind != "screenshot":
        db.execute(
            update(Artwork)
            .where(
                Artwork.library_item_id == library_item_id,
                Artwork.kind == kind,
            )
            .values(is_primary=False)
        )

    artwork = Artwork(
        library_item_id=library_item_id,
        collection_id=collection_id,
        kind=kind,
        source="local_upload",
        file_path=filename,
        url=f"/api/v1/artwork/file/{filename}",
        is_primary=is_primary,
    )
    db.add(artwork)
    db.flush()
    return artwork


def resolve_artwork_file(filename: str) -> Optional[Path]:
    safe_name = Path(filename).name
    if safe_name != filename:
        return None
    settings = get_settings()
    target = settings.storage_path / "artwork" / safe_name
    if target.is_file():
        return target
    return None
