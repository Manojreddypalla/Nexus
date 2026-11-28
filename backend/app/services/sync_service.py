import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, sanitize_log_message
from app.models.core import (
    Artwork,
    ExternalIdentifier,
    ImportedMetadata,
    LibraryItem,
    MetadataOverride,
    ProviderConnection,
)
from app.models.gaming import Achievement, Game, PlaytimeSnapshot
from app.models.infrastructure import Service, SynchronizationJob, SynchronizationLog
from app.models.reading import Book, ReadingProgress, ReadingProgressSnapshot, ReadingSeries
from app.models.watching import Movie, TelevisionSeries, WatchProgress
from app.providers import PROVIDER_REGISTRY
from app.services.activity_service import record_activity
from app.services.playtime_service import recalculate_game_playtime


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _get_credentials(conn: ProviderConnection) -> Dict[str, Any]:
    if not conn.encrypted_credentials:
        return {}
    raw = decrypt_secret(conn.encrypted_credentials)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


async def run_provider_sync(
    db: Session,
    conn: ProviderConnection,
    sync_mode: str = "incremental",
    provider_instance=None,
) -> SynchronizationJob:
    """Execute an idempotent, transactional sync for a ProviderConnection.

    Preserves all MetadataOverride fields, local_upload artwork, manual playtime
    adjustments, ratings, and reviews.
    """
    creds = _get_credentials(conn)
    secrets_to_redact = [str(v) for v in creds.values() if isinstance(v, str)]

    job = SynchronizationJob(
        provider_connection_id=conn.id,
        status="running",
        sync_mode=sync_mode,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    def log(level: str, msg: str):
        db.add(
            SynchronizationLog(
                job_id=job.id,
                level=level,
                message=sanitize_log_message(msg, secrets_to_redact),
            )
        )

    if provider_instance is None:
        provider_cls = PROVIDER_REGISTRY.get(conn.provider_type)
        if not provider_cls:
            job.status = "failed"
            job.error_summary = f"Unsupported provider type: {conn.provider_type}"
            job.finished_at = datetime.now(timezone.utc)
            log("error", job.error_summary)
            db.commit()
            return job
        provider_instance = provider_cls(base_url=conn.base_url, credentials=creds, config=conn.config_json)

    try:
        log("info", f"Starting {sync_mode} sync for {conn.name} ({conn.provider_type})")
        items = await provider_instance.fetch_library()
        log("info", f"Fetched {len(items)} items from {conn.provider_type}")

        for entry in items:
            ext_id = str(entry["external_id"])
            ext_link = db.scalar(
                select(ExternalIdentifier).where(
                    ExternalIdentifier.provider_connection_id == conn.id,
                    ExternalIdentifier.external_id == ext_id,
                )
            )
            created = False
            if ext_link:
                item = db.get(LibraryItem, ext_link.library_item_id)
            else:
                item = None

            if item is None:
                created = True
                item = LibraryItem(
                    user_id=conn.user_id,
                    media_type=entry["media_type"],
                    title=entry["title"],
                    description=entry.get("description"),
                    release_date=entry.get("release_date"),
                    genres=entry.get("genres", []),
                    publisher=entry.get("publisher"),
                    source=conn.provider_type,
                    status=entry.get("reading_status") or ("completed" if entry.get("played") else "not_played"),
                    is_demo=False,
                )
                db.add(item)
                db.flush()
                db.add(
                    ExternalIdentifier(
                        library_item_id=item.id,
                        provider_connection_id=conn.id,
                        provider_type=conn.provider_type,
                        external_id=ext_id,
                        external_url=entry.get("external_url"),
                    )
                )
                job.items_created += 1
            else:
                # Respect MetadataOverride fields
                overridden_fields = {
                    o.field_name
                    for o in db.scalars(
                        select(MetadataOverride).where(MetadataOverride.library_item_id == item.id)
                    )
                }
                if "title" not in overridden_fields:
                    item.title = entry["title"]
                if "description" not in overridden_fields and entry.get("description"):
                    item.description = entry["description"]
                if "genres" not in overridden_fields and entry.get("genres"):
                    item.genres = entry["genres"]
                if "release_date" not in overridden_fields and entry.get("release_date"):
                    item.release_date = entry["release_date"]
                job.items_updated += 1

            # Upsert ImportedMetadata
            imp = db.scalar(
                select(ImportedMetadata).where(
                    ImportedMetadata.library_item_id == item.id,
                    ImportedMetadata.provider_type == conn.provider_type,
                )
            )
            if imp:
                imp.data_json = entry.get("raw", {})
                imp.synced_at = datetime.now(timezone.utc)
            else:
                db.add(
                    ImportedMetadata(
                        library_item_id=item.id,
                        provider_type=conn.provider_type,
                        data_json=entry.get("raw", {}),
                    )
                )

            # Upsert provider artwork only if user has NOT uploaded custom artwork for that kind
            for kind, url_key in (("cover", "cover_url"), ("banner", "banner_url"), ("logo", "logo_url"), ("icon", "icon_url")):
                art_url = entry.get(url_key)
                if not art_url:
                    continue
                has_local = db.scalar(
                    select(Artwork.id).where(
                        Artwork.library_item_id == item.id,
                        Artwork.kind == kind,
                        Artwork.source == "local_upload",
                    )
                )
                if has_local:
                    continue
                existing_prov_art = db.scalar(
                    select(Artwork).where(
                        Artwork.library_item_id == item.id,
                        Artwork.kind == kind,
                        Artwork.source == "provider_url",
                    )
                )
                if existing_prov_art:
                    existing_prov_art.url = art_url
                else:
                    db.add(
                        Artwork(
                            library_item_id=item.id,
                            kind=kind,
                            source="provider_url",
                            url=art_url,
                            is_primary=True,
                        )
                    )

            # Provider-specific normalization
            if conn.provider_type == "steam":
                await _sync_steam_game(db, conn, item, entry, created, provider_instance)
            elif conn.provider_type == "jellyfin":
                _sync_jellyfin_media(db, conn, item, entry)
            elif conn.provider_type == "komga":
                _sync_komga_series(db, conn, item, entry)

            job.items_processed += 1

        now = datetime.now(timezone.utc)
        conn.last_sync_at = now
        conn.last_sync_status = "completed"
        conn.last_error = None
        job.status = "completed"
        job.finished_at = now
        log("info", f"Sync completed: {job.items_processed} processed ({job.items_created} created, {job.items_updated} updated)")

        # Update associated Service status if present
        svc = db.scalar(select(Service).where(Service.provider_connection_id == conn.id))
        if svc:
            svc.status = "online"
            svc.last_checked_at = now
            svc.last_error = None

        db.commit()
        return job

    except Exception as exc:
        db.rollback()
        err_msg = sanitize_log_message(str(exc), secrets_to_redact)
        # Re-attach job & conn after rollback
        job = db.get(SynchronizationJob, job.id)
        conn_obj = db.get(ProviderConnection, conn.id)
        if job:
            job.status = "failed"
            job.error_summary = err_msg
            job.finished_at = datetime.now(timezone.utc)
            db.add(SynchronizationLog(job_id=job.id, level="error", message=err_msg))
        if conn_obj:
            conn_obj.last_sync_status = "failed"
            conn_obj.last_error = err_msg
        db.commit()
        return job


async def _sync_steam_game(db: Session, conn: ProviderConnection, item: LibraryItem, entry: Dict[str, Any], created: bool, provider_instance=None):
    game = db.get(Game, item.id)
    new_steam_sec = int(entry.get("steam_playtime_seconds", 0))
    new_recent_sec = int(entry.get("steam_recent_2w_seconds", 0))
    last_played_ts = entry.get("last_played_ts")
    last_played_dt = datetime.fromtimestamp(last_played_ts, tz=timezone.utc) if last_played_ts else None

    if not game:
        game = Game(
            library_item_id=item.id,
            steam_appid=entry.get("steam_appid"),
            steam_playtime_seconds=new_steam_sec,
            steam_recent_2w_seconds=new_recent_sec,
            last_played_at=last_played_dt,
        )
        db.add(game)
        db.flush()
    else:
        game.steam_appid = entry.get("steam_appid")
        game.steam_playtime_seconds = new_steam_sec
        game.steam_recent_2w_seconds = new_recent_sec
        if last_played_dt and (not game.last_played_at or last_played_dt > game.last_played_at.replace(tzinfo=timezone.utc)):
            game.last_played_at = last_played_dt

    db.add(
        PlaytimeSnapshot(
            game_id=item.id,
            provider_connection_id=conn.id,
            steam_total_seconds=new_steam_sec,
            steam_recent_seconds=new_recent_sec,
        )
    )
    recalculate_game_playtime(db, game)

    # Sync achievements if game has playtime and provider supports it
    if provider_instance and hasattr(provider_instance, "fetch_achievements") and entry.get("steam_appid") and new_steam_sec > 0:
        achs = await provider_instance.fetch_achievements(int(entry["steam_appid"]))
        for a in achs:
            ext_ach_id = a.get("external_id")
            if not ext_ach_id:
                continue
            existing_ach = db.scalar(
                select(Achievement).where(Achievement.game_id == item.id, Achievement.external_id == ext_ach_id)
            )
            unlock_dt = datetime.fromtimestamp(a["unlocktime"], tz=timezone.utc) if a.get("unlocktime") else None
            if existing_ach:
                existing_ach.is_unlocked = a["is_unlocked"]
                existing_ach.unlocked_at = unlock_dt
            else:
                db.add(
                    Achievement(
                        game_id=item.id,
                        external_id=ext_ach_id,
                        name=a["name"],
                        description=a.get("description"),
                        is_unlocked=a["is_unlocked"],
                        unlocked_at=unlock_dt,
                    )
                )

    if created:
        record_activity(
            db=db,
            user_id=conn.user_id,
            library_item_id=item.id,
            provider_connection_id=conn.id,
            event_type="game_added",
            title=f"Imported {item.title} from Steam",
            source_provider="steam",
            provenance="imported",
            occurred_at=datetime.now(timezone.utc),
            dedup_key=f"steam_added_{conn.id}_{entry['external_id']}",
        )


def _sync_jellyfin_media(db: Session, conn: ProviderConnection, item: LibraryItem, entry: Dict[str, Any]):
    if entry["media_type"] == "movie":
        movie = db.get(Movie, item.id)
        if not movie:
            movie = Movie(
                library_item_id=item.id,
                runtime_seconds=entry.get("runtime_seconds"),
                director=entry.get("director"),
                cast_list=entry.get("cast_list", []),
                jellyfin_item_id=entry["external_id"],
                jellyfin_library_name=entry.get("library_name"),
            )
            db.add(movie)
        else:
            movie.runtime_seconds = entry.get("runtime_seconds")
            movie.director = entry.get("director")
            movie.cast_list = entry.get("cast_list", [])
    else:
        tv = db.get(TelevisionSeries, item.id)
        if not tv:
            tv = TelevisionSeries(
                library_item_id=item.id,
                is_anime=entry.get("is_anime", False),
                episode_runtime_seconds=entry.get("runtime_seconds"),
                jellyfin_item_id=entry["external_id"],
                jellyfin_library_name=entry.get("library_name"),
            )
            db.add(tv)

    wp = db.scalar(
        select(WatchProgress).where(
            WatchProgress.library_item_id == item.id,
            WatchProgress.episode_id.is_(None),
            WatchProgress.user_id == conn.user_id,
        )
    )
    last_played = _parse_iso_dt(entry.get("last_played_date"))
    if not wp:
        wp = WatchProgress(
            library_item_id=item.id,
            user_id=conn.user_id,
            provider_watched=entry.get("played", False),
            provider_position_seconds=entry.get("position_seconds", 0),
            provider_play_count=entry.get("play_count", 0),
            provider_last_played_at=last_played,
            completion_percent=entry.get("completion_percent", 0.0),
            is_completed=entry.get("played", False),
        )
        db.add(wp)
    else:
        wp.provider_watched = entry.get("played", False)
        wp.provider_position_seconds = entry.get("position_seconds", 0)
        wp.provider_play_count = entry.get("play_count", 0)
        wp.provider_last_played_at = last_played
        if not wp.local_status_override:
            wp.completion_percent = entry.get("completion_percent", 0.0)
            wp.is_completed = entry.get("played", False)

    if entry.get("played") and last_played:
        record_activity(
            db=db,
            user_id=conn.user_id,
            library_item_id=item.id,
            provider_connection_id=conn.id,
            event_type="movie_watched" if entry["media_type"] == "movie" else "episode_watched",
            title=f"Watched {item.title}",
            source_provider="jellyfin",
            provenance="imported",
            occurred_at=last_played,
            duration_seconds=entry.get("runtime_seconds"),
            dedup_key=f"jf_watched_{entry['external_id']}_{last_played.date().isoformat()}",
        )


def _sync_komga_series(db: Session, conn: ProviderConnection, item: LibraryItem, entry: Dict[str, Any]):
    series = db.get(ReadingSeries, item.id)
    if not series:
        series = ReadingSeries(
            library_item_id=item.id,
            media_subtype=entry["media_type"],
            publication_status=entry.get("publication_status"),
            reading_status=entry.get("reading_status", "plan_to_read"),
            total_books=entry.get("total_books", 0),
            total_pages=entry.get("total_pages", 0),
            komga_series_id=entry["external_id"],
            komga_library_id=entry.get("komga_library_id"),
            komga_library_name=entry.get("komga_library_name"),
        )
        db.add(series)
        db.flush()
    else:
        series.publication_status = entry.get("publication_status")
        series.total_books = entry.get("total_books", 0)
        series.total_pages = entry.get("total_pages", 0)

    pages_read_total = 0
    for b_data in entry.get("books", []):
        k_book_id = b_data["komga_book_id"]
        book = db.scalar(select(Book).where(Book.series_id == item.id, Book.komga_book_id == k_book_id))
        if not book:
            book = Book(
                series_id=item.id,
                komga_book_id=k_book_id,
                number=b_data["number"],
                sort_number=b_data["sort_number"],
                title=b_data["title"],
                page_count=b_data["page_count"],
                cover_url=b_data.get("cover_url"),
                release_date=b_data.get("release_date"),
            )
            db.add(book)
            db.flush()
        else:
            book.title = b_data["title"]
            book.page_count = b_data["page_count"]

        rp = db.scalar(
            select(ReadingProgress).where(
                ReadingProgress.series_id == item.id,
                ReadingProgress.book_id == book.id,
                ReadingProgress.user_id == conn.user_id,
            )
        )
        last_read = _parse_iso_dt(b_data.get("last_read_at"))
        if not rp:
            rp = ReadingProgress(
                series_id=item.id,
                book_id=book.id,
                user_id=conn.user_id,
                provider_completed=b_data["completed"],
                provider_page=b_data["page"],
                provider_last_read_at=last_read,
            )
            db.add(rp)
        else:
            rp.provider_completed = b_data["completed"]
            rp.provider_page = b_data["page"]
            rp.provider_last_read_at = last_read

        if b_data["completed"]:
            pages_read_total += b_data["page_count"]
            if last_read:
                record_activity(
                    db=db,
                    user_id=conn.user_id,
                    library_item_id=item.id,
                    provider_connection_id=conn.id,
                    event_type="manga_book_completed",
                    title=f"Completed {item.title} - {book.title}",
                    source_provider="komga",
                    provenance="imported",
                    occurred_at=last_read,
                    dedup_key=f"komga_book_{k_book_id}_{last_read.date().isoformat()}",
                )
        else:
            pages_read_total += b_data["page"]

    db.add(
        ReadingProgressSnapshot(
            series_id=item.id,
            books_completed=entry.get("books_completed", 0),
            pages_read=pages_read_total,
        )
    )
