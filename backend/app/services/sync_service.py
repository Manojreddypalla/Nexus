import json
import uuid
import traceback
from pathlib import Path
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, encrypt_secret, sanitize_log_message
from app.models.core import (
    Artwork,
    ExternalIdentifier,
    ImportedMetadata,
    LibraryItem,
    MetadataOverride,
    ProviderConnection,
    ProviderLibrary,
    SuppressedLibraryItem,
)
from app.models.gaming import Achievement, Game, PlaytimeSnapshot
from app.models.infrastructure import Service, SynchronizationJob, SynchronizationLog
from app.models.reading import Book, ReadingProgress, ReadingProgressSnapshot, ReadingSeries
from app.models.watching import Episode, JellyfinQueueItem, Movie, Season, TelevisionSeries, WatchProgress
from app.providers import PROVIDER_REGISTRY
from app.models.provider_gaming import GameProviderOwnership, ProviderSyncLease
from app.services.epic_service import sync_epic_game
from app.providers.epic import EpicError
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


class SyncAlreadyRunning(ValueError):
    pass


async def run_provider_sync(db, conn, sync_mode="incremental", provider_instance=None):
    now = datetime.now(timezone.utc)
    token = str(uuid.uuid4())
    changed = db.execute(update(ProviderSyncLease).where(
        ProviderSyncLease.connection_id == conn.id, ProviderSyncLease.expires_at < now
    ).values(token=token, expires_at=now + timedelta(minutes=20)).execution_options(synchronize_session=False)).rowcount
    if not changed:
        try:
            with db.begin_nested():
                db.add(ProviderSyncLease(connection_id=conn.id, token=token, expires_at=now + timedelta(minutes=20)))
                db.flush()
        except IntegrityError:
            raise SyncAlreadyRunning("A synchronization is already running for this connection")
    db.commit()
    conn_id = conn.id
    try:
        return await _run_provider_sync(db, conn, sync_mode, provider_instance)
    finally:
        db.rollback()
        db.execute(delete(ProviderSyncLease).where(ProviderSyncLease.connection_id == conn_id, ProviderSyncLease.token == token))
        db.commit()


async def _run_provider_sync(
    db: Session,
    conn: ProviderConnection,
    sync_mode: str = "incremental",
    provider_instance=None,
) -> SynchronizationJob:
    """Execute an idempotent, transactional sync for a ProviderConnection.

    Preserves MetadataOverride fields, local_upload artwork, manual playtime
    adjustments, ratings, and reviews. Respects SuppressedLibraryItem & ProviderLibrary.is_sync_enabled.
    """
    creds = _get_credentials(conn)
    secrets_to_redact = [str(v) for v in creds.values() if isinstance(v, str)]

    job = SynchronizationJob(
        provider_connection_id=conn.id,
        status="running",
        sync_mode=sync_mode,
    )
    db.add(job)
    conn.last_attempted_sync_at = datetime.now(timezone.utc)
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

        if conn.provider_type == "epic":
            auth = await provider_instance.prepare()
            conn.encrypted_credentials = encrypt_secret(json.dumps(auth["credentials"]))
            conn.config_json = {**(conn.config_json or {}), "account": auth["account"], "authentication_status": "connected"}
            db.commit()  # Persist rotating refresh tokens before optional metadata calls.
            cached = db.scalars(select(GameProviderOwnership).where(GameProviderOwnership.provider_connection_id == conn.id)).all()
            now = datetime.now(timezone.utc)
            provider_instance.catalog_cache = {}
            provider_instance.catalog_fallback = {}
            provider_instance.achievement_cache = {}
            for owned in cached:
                raw = owned.metadata_json or {}
                if raw.get("catalog"):
                    provider_instance.catalog_fallback[owned.external_id] = {"data": raw["catalog"], "fetched_at": raw.get("catalog_fetched_at")}
                for name, ttl, target in (("catalog", timedelta(days=7), provider_instance.catalog_cache),
                                          ("achievements", timedelta(hours=24), provider_instance.achievement_cache)):
                    stamp = _parse_iso_dt(raw.get(name + "_fetched_at"))
                    if raw.get(name) and stamp and now - stamp < ttl:
                        target[owned.external_id] = {"data": raw[name], "fetched_at": stamp.isoformat()}
        # 1. Discover & upsert ProviderLibrary rows for Jellyfin / Komga
        lib_map: Dict[str, ProviderLibrary] = {}
        if conn.provider_type in ("jellyfin", "komga") and hasattr(provider_instance, "fetch_libraries"):
            try:
                discovered_libs = await provider_instance.fetch_libraries()
                for idx, dlib in enumerate(discovered_libs):
                    ext_lib_id = str(dlib["external_library_id"])
                    plib = db.scalar(
                        select(ProviderLibrary).where(
                            ProviderLibrary.provider_connection_id == conn.id,
                            ProviderLibrary.external_library_id == ext_lib_id,
                        )
                    )
                    if not plib:
                        plib = ProviderLibrary(
                            provider_connection_id=conn.id,
                            provider_type=conn.provider_type,
                            external_library_id=ext_lib_id,
                            original_name=dlib["name"],
                            media_category=dlib.get("media_category"),
                            sort_order=idx,
                            last_synced_at=datetime.now(timezone.utc),
                        )
                        db.add(plib)
                        db.flush()
                    else:
                        plib.original_name = dlib["name"]
                        plib.last_synced_at = datetime.now(timezone.utc)
                    lib_map[ext_lib_id] = plib
            except Exception as exc:
                log("warning", f"Library discovery warning: {exc}")

        suppressed_ids: Set[str] = {
            s.external_id
            for s in db.scalars(
                select(SuppressedLibraryItem).where(SuppressedLibraryItem.provider_connection_id == conn.id)
            ).all()
        }

        items = await provider_instance.fetch_library()
        progress_user = getattr(provider_instance, "progress_user", None)
        if conn.provider_type == "komga" and progress_user and progress_user.get("id"):
            conn.config_json = {**(conn.config_json or {}), "progress_user_id": progress_user["id"],
                                "progress_user_email": progress_user.get("email")}
        log("info", f"Fetched {len(items)} items from {conn.provider_type}")
        seen_ext_ids: Set[str] = set()

        for entry in items:
            if conn.provider_type == "komga":
                entry["cover_url"] = f"/api/v1/artwork/komga/{conn.id}/series/{entry['external_id']}"
                for book_data in entry.get("books", []):
                    book_data["cover_url"] = f"/api/v1/artwork/komga/{conn.id}/books/{book_data['komga_book_id']}"
            ext_id = str(entry["external_id"])
            if ext_id in suppressed_ids:
                continue

            ext_lib_id = entry.get("external_library_id") or entry.get("komga_library_id")
            plib = lib_map.get(str(ext_lib_id)) if ext_lib_id else None
            if plib and not plib.is_sync_enabled:
                continue

            seen_ext_ids.add(ext_id)
            ext_link = db.scalar(
                select(ExternalIdentifier).where(
                    ExternalIdentifier.provider_connection_id == conn.id,
                    ExternalIdentifier.external_id == ext_id,
                )
            )
            created = False
            item = db.get(LibraryItem, ext_link.library_item_id) if ext_link else None

            if item is None and conn.provider_type == "epic":
                # Unambiguous exact title matches can attach another ownership record.
                candidates = db.scalars(select(LibraryItem).where(LibraryItem.user_id == conn.user_id,
                    LibraryItem.media_type == "game", LibraryItem.title == entry["title"])).all()
                if len(candidates) == 1:
                    item = candidates[0]
                    db.add(ExternalIdentifier(library_item_id=item.id, provider_connection_id=conn.id,
                        provider_type="epic", external_id=ext_id, external_url=entry.get("external_url")))
            if item is None:
                created = True
                init_status = entry.get("reading_status") or (
                    "completed"
                    if entry.get("played")
                    else (
                        "watching"
                        if (entry.get("position_seconds", 0) > 0 or 0 < entry.get("completion_percent", 0.0) < 100)
                        else ("unspecified" if entry.get("steam_playtime_seconds", 0) > 0 else "not_played")
                    )
                )
                item = LibraryItem(
                    user_id=conn.user_id,
                    media_type=entry["media_type"],
                    title=entry["title"],
                    original_title=entry.get("original_title"),
                    description=entry.get("description"),
                    release_date=entry.get("release_date"),
                    genres=entry.get("genres", []),
                    publisher=entry.get("publisher"),
                    author=entry.get("author"),
                    artist=entry.get("artist"),
                    source=conn.provider_type,
                    status=init_status,
                    provider_is_favorite=bool(entry.get("is_favorite", False)),
                    community_rating=entry.get("community_rating"),
                    critic_rating=entry.get("critic_rating"),
                    official_rating=entry.get("official_rating"),
                    tagline=entry.get("tagline"),
                    studios=entry.get("studios") or [],
                    external_provider_ids=entry.get("external_provider_ids") or {},
                    date_created_provider=_parse_iso_dt(entry.get("date_created")),
                    provider_library_id=plib.id if plib else None,
                    is_available_on_provider=True,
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
                item.is_available_on_provider = True
                if plib:
                    item.provider_library_id = plib.id
                overridden_fields = {
                    o.field_name
                    for o in db.scalars(
                        select(MetadataOverride).where(MetadataOverride.library_item_id == item.id)
                    )
                }
                if "title" not in overridden_fields:
                    item.title = entry["title"]
                if "original_title" not in overridden_fields and entry.get("original_title"):
                    item.original_title = entry.get("original_title")
                if "description" not in overridden_fields and entry.get("description"):
                    item.description = entry["description"]
                if "genres" not in overridden_fields and entry.get("genres"):
                    item.genres = entry["genres"]
                if "release_date" not in overridden_fields and entry.get("release_date"):
                    item.release_date = entry["release_date"]
                if conn.provider_type == "komga":
                    for field in ("author", "artist", "publisher"):
                        if field not in overridden_fields and entry.get(field) is not None:
                            setattr(item, field, entry[field])
                    if entry.get("date_created"):
                        item.date_created_provider = _parse_iso_dt(entry["date_created"])
                    if "status" not in overridden_fields:
                        item.status = entry.get("reading_status", "unknown")
                if conn.provider_type == "jellyfin":
                    item.provider_is_favorite = bool(entry.get("is_favorite", False))
                    if entry.get("community_rating") is not None:
                        item.community_rating = entry["community_rating"]
                    if entry.get("critic_rating") is not None:
                        item.critic_rating = entry["critic_rating"]
                    if entry.get("official_rating"):
                        item.official_rating = entry["official_rating"]
                    if entry.get("tagline"):
                        item.tagline = entry["tagline"]
                    if entry.get("studios"):
                        item.studios = entry["studios"]
                    if entry.get("external_provider_ids"):
                        item.external_provider_ids = entry["external_provider_ids"]
                    if entry.get("date_created"):
                        item.date_created_provider = _parse_iso_dt(entry.get("date_created"))
                    if "status" not in overridden_fields:
                        if entry.get("played"):
                            item.status = "completed"
                        elif entry.get("position_seconds", 0) > 0 or 0 < entry.get("completion_percent", 0.0) < 100:
                            item.status = "watching"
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

            # For Jellyfin, route artwork through authenticated backend proxy so tokens stay server-side
            if conn.provider_type == "jellyfin":
                entry["cover_url"] = f"/api/v1/artwork/jellyfin/{conn.id}/{ext_id}?kind=Primary"
                entry["banner_url"] = f"/api/v1/artwork/jellyfin/{conn.id}/{ext_id}?kind=Backdrop"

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

            if conn.provider_type == "epic":
                sync_epic_game(db, conn, item, entry)
            elif conn.provider_type == "steam":
                await _sync_steam_game(db, conn, item, entry, created, provider_instance)
            elif conn.provider_type == "jellyfin":
                _sync_jellyfin_media(db, conn, item, entry)
            elif conn.provider_type == "komga":
                _sync_komga_series(db, conn, item, entry)

            job.items_processed += 1

        # Mark items no longer returned by provider as unavailable (never delete user notes/ratings!)
        if seen_ext_ids and sync_mode == "full":
            existing_links = db.scalars(
                select(ExternalIdentifier).where(ExternalIdentifier.provider_connection_id == conn.id)
            ).all()
            for el in existing_links:
                if el.external_id not in seen_ext_ids:
                    it = db.get(LibraryItem, el.library_item_id)
                    if it:
                        it.is_available_on_provider = False

        # Sync Jellyfin Resume (Continue Watching) and Next Up queues
        if conn.provider_type == "jellyfin":
            await _sync_jellyfin_queues(db, conn, provider_instance)

        if conn.provider_type == "epic":
            conn.config_json = {**(conn.config_json or {}), "sync_details": getattr(provider_instance, "sync_details", {})}
        now = datetime.now(timezone.utc)
        conn.last_sync_at = now
        conn.last_sync_status = "completed"
        conn.last_error = None
        conn.consecutive_failures = 0
        conn.next_retry_at = None
        job.status = "completed"
        job.finished_at = now
        log("info", f"Sync completed: {job.items_processed} processed ({job.items_created} created, {job.items_updated} updated)")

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
        job = db.get(SynchronizationJob, job.id)
        conn_obj = db.get(ProviderConnection, conn.id)
        if job:
            job.status = "failed"
            job.error_summary = err_msg
            job.finished_at = datetime.now(timezone.utc)
            db.add(SynchronizationLog(job_id=job.id, level="error", message=err_msg))
            frames = traceback.extract_tb(exc.__traceback__)
            if frames:
                frame = frames[-1]
                db.add(SynchronizationLog(job_id=job.id, level="error", message=f"Failure location: {frame.name} ({Path(frame.filename).name}:{frame.lineno})"))
        if conn_obj:
            if conn_obj.provider_type == "epic" and isinstance(exc, EpicError) and exc.code in ("reauthentication_required", "account_mismatch"):
                conn_obj.config_json = {**(conn_obj.config_json or {}), "authentication_status": exc.code}
            conn_obj.last_sync_status = "failed"
            conn_obj.last_error = err_msg
            conn_obj.consecutive_failures = (conn_obj.consecutive_failures or 0) + 1
            backoff_mins = min(60, 2 ** min(conn_obj.consecutive_failures, 6))
            conn_obj.next_retry_at = datetime.now(timezone.utc) + timedelta(minutes=backoff_mins)
        db.commit()
        return job


async def _sync_steam_game(db: Session, conn: ProviderConnection, item: LibraryItem, entry: Dict[str, Any], created: bool, provider_instance=None):
    game = db.get(Game, item.id)
    new_steam_sec = int(entry.get("steam_playtime_seconds", 0))
    new_recent_sec = int(entry.get("steam_recent_2w_seconds", 0))
    last_played_ts = entry.get("last_played_ts")
    last_played_dt = datetime.fromtimestamp(last_played_ts, tz=timezone.utc) if last_played_ts else None
    now = datetime.now(timezone.utc)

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
        old_steam_sec = game.steam_playtime_seconds
        if new_steam_sec > old_steam_sec:
            delta = new_steam_sec - old_steam_sec
            record_activity(
                db=db,
                user_id=conn.user_id,
                library_item_id=item.id,
                provider_connection_id=conn.id,
                event_type="steam_playtime_observed",
                title=f"Steam playtime increased by {round(delta / 3600, 1)}h for {item.title}",
                source_provider="steam",
                provenance="observed",
                occurred_at=now,
                duration_seconds=delta,
                dedup_key=f"steam_delta_{conn.id}_{entry['external_id']}_{old_steam_sec}_{new_steam_sec}",
            )
        game.steam_appid = entry.get("steam_appid")
        game.steam_playtime_seconds = new_steam_sec
        game.steam_recent_2w_seconds = new_recent_sec
        if last_played_dt and (not game.last_played_at or last_played_dt > game.last_played_at.replace(tzinfo=timezone.utc)):
            game.last_played_at = last_played_dt

    # Separate historical Steam playtime from active personal status:
    # if a game is still marked 'not_played' (and not user-overridden), move it to 'unspecified' rather than 'playing'
    if new_steam_sec > 0 and item.status == "not_played":
        has_status_override = db.scalar(
            select(MetadataOverride.id).where(
                MetadataOverride.library_item_id == item.id,
                MetadataOverride.field_name == "status",
            )
        )
        if not has_status_override:
            item.status = "unspecified"

    db.add(
        PlaytimeSnapshot(
            game_id=item.id,
            provider_connection_id=conn.id,
            steam_total_seconds=new_steam_sec,
            steam_recent_seconds=new_recent_sec,
        )
    )
    recalculate_game_playtime(db, game)

    if provider_instance and hasattr(provider_instance, "fetch_achievements") and entry.get("steam_appid") and new_recent_sec > 0:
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
            occurred_at=now,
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
                media_info_json=entry.get("media_info") or {},
            )
            db.add(movie)
        else:
            movie.runtime_seconds = entry.get("runtime_seconds")
            movie.director = entry.get("director")
            movie.cast_list = entry.get("cast_list", [])
            movie.jellyfin_library_name = entry.get("library_name")
            movie.media_info_json = entry.get("media_info") or {}
    else:
        tv = db.get(TelevisionSeries, item.id)
        seasons_data = entry.get("seasons") or []
        episodes_data = entry.get("episodes") or []
        if not tv:
            tv = TelevisionSeries(
                library_item_id=item.id,
                is_anime=entry.get("is_anime", False),
                total_seasons=len(seasons_data),
                total_episodes=len(episodes_data),
                episode_runtime_seconds=entry.get("runtime_seconds"),
                jellyfin_item_id=entry["external_id"],
                jellyfin_library_name=entry.get("library_name"),
            )
            db.add(tv)
            db.flush()
        else:
            tv.jellyfin_library_name = entry.get("library_name")
            if seasons_data:
                tv.total_seasons = len(seasons_data)
            if episodes_data:
                tv.total_episodes = len(episodes_data)

        # Upsert Seasons & Episodes
        season_by_jf_id: Dict[str, Season] = {}
        season_by_num: Dict[int, Season] = {}
        for s_data in seasons_data:
            s_jf_id = s_data["jellyfin_item_id"]
            season = db.scalar(select(Season).where(Season.series_id == item.id, Season.jellyfin_item_id == s_jf_id))
            if not season:
                season = Season(
                    series_id=item.id,
                    season_number=s_data["season_number"],
                    title=s_data["title"],
                    overview=s_data.get("overview"),
                    jellyfin_item_id=s_jf_id,
                )
                db.add(season)
                db.flush()
            else:
                season.title = s_data["title"]
                season.overview = s_data.get("overview")
            season_by_jf_id[s_jf_id] = season
            season_by_num[s_data["season_number"]] = season

        for ep_data in episodes_data:
            ep_jf_id = ep_data["jellyfin_item_id"]
            parent_season = season_by_jf_id.get(ep_data.get("season_jellyfin_id")) or season_by_num.get(ep_data["season_number"])
            if not parent_season:
                parent_season = Season(series_id=item.id, season_number=ep_data["season_number"], title=f"Season {ep_data['season_number']}")
                db.add(parent_season)
                db.flush()
                season_by_num[ep_data["season_number"]] = parent_season
            ep = db.scalar(select(Episode).where(Episode.series_id == item.id, Episode.jellyfin_item_id == ep_jf_id))
            ep_lp = _parse_iso_dt(ep_data.get("last_played_date"))
            if not ep:
                ep = Episode(
                    season_id=parent_season.id,
                    series_id=item.id,
                    episode_number=ep_data["episode_number"],
                    title=ep_data["title"],
                    overview=ep_data.get("overview"),
                    runtime_seconds=ep_data.get("runtime_seconds"),
                    air_date=ep_data.get("air_date"),
                    jellyfin_item_id=ep_jf_id,
                    is_played=ep_data.get("is_played", False),
                    position_seconds=ep_data.get("position_seconds", 0),
                    completion_percent=ep_data.get("completion_percent", 0.0),
                    last_played_at=ep_lp,
                    media_info_json=ep_data.get("media_info") or {},
                )
                db.add(ep)
            else:
                ep.title = ep_data["title"]
                ep.overview = ep_data.get("overview")
                ep.runtime_seconds = ep_data.get("runtime_seconds")
                ep.is_played = ep_data.get("is_played", False)
                ep.position_seconds = ep_data.get("position_seconds", 0)
                ep.completion_percent = ep_data.get("completion_percent", 0.0)
                ep.last_played_at = ep_lp
                ep.media_info_json = ep_data.get("media_info") or {}

        # Derive series completion percentage from episodes if available
        if episodes_data and not entry.get("completion_percent"):
            watched_eps = sum(1 for e in episodes_data if e.get("is_played"))
            entry["completion_percent"] = round((watched_eps / len(episodes_data)) * 100.0, 1)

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


async def _sync_jellyfin_queues(db: Session, conn: ProviderConnection, provider_instance):
    """Persist Jellyfin Resume (Continue Watching) and Next Up queues."""
    jf_uid = (provider_instance.credentials or {}).get("jellyfin_user_id") or (conn.config_json or {}).get("jellyfin_user_id")
    for qtype, fetcher_name in (("resume", "fetch_resume_items"), ("next_up", "fetch_next_up")):
        if not hasattr(provider_instance, fetcher_name):
            continue
        try:
            entries = await getattr(provider_instance, fetcher_name)()
        except Exception:
            continue
        # Replace queue for this connection + queue_type
        for old in db.scalars(
            select(JellyfinQueueItem).where(
                JellyfinQueueItem.provider_connection_id == conn.id,
                JellyfinQueueItem.queue_type == qtype,
            )
        ).all():
            db.delete(old)
        db.flush()

        for ent in entries:
            target_ext_id = ent.get("series_jellyfin_id") or ent["jellyfin_item_id"]
            ext_link = db.scalar(
                select(ExternalIdentifier).where(
                    ExternalIdentifier.provider_connection_id == conn.id,
                    ExternalIdentifier.external_id == target_ext_id,
                )
            )
            db.add(
                JellyfinQueueItem(
                    provider_connection_id=conn.id,
                    user_id=conn.user_id,
                    jellyfin_user_id=jf_uid,
                    queue_type=qtype,
                    jellyfin_item_id=ent["jellyfin_item_id"],
                    library_item_id=ext_link.library_item_id if ext_link else None,
                    series_jellyfin_id=ent.get("series_jellyfin_id"),
                    title=ent["title"],
                    series_title=ent.get("series_title"),
                    media_type=ent.get("media_type", "Episode"),
                    season_number=ent.get("season_number"),
                    episode_number=ent.get("episode_number"),
                    overview=ent.get("overview"),
                    position_seconds=ent.get("position_seconds", 0),
                    runtime_seconds=ent.get("runtime_seconds"),
                    completion_percent=ent.get("completion_percent", 0.0),
                    last_played_at=_parse_iso_dt(ent.get("last_played_date")),
                    image_url=f"/api/v1/artwork/jellyfin/{conn.id}/{ent['jellyfin_item_id']}?kind=Primary",
                    external_url=ent.get("external_url"),
                    position_order=ent.get("position_order", 0),
                )
            )


def _sync_komga_series(db: Session, conn: ProviderConnection, item: LibraryItem, entry: Dict[str, Any]):
    item.custom_fields = {**(item.custom_fields or {}), "komga_on_deck_book_id": entry.get("on_deck_book_id")}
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
        series.reading_status = entry.get("reading_status", "unknown")
        series.total_books = entry.get("total_books", 0)
        series.total_pages = entry.get("total_pages", 0)
        series.komga_library_id = entry.get("komga_library_id")
        series.komga_library_name = entry.get("komga_library_name")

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
            book.sort_number = b_data["sort_number"]
            book.number = b_data["number"]
            book.cover_url = b_data.get("cover_url")

        if not b_data.get("progress_known", True):
            continue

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
            old_page = rp.provider_page
            new_page = b_data["page"]
            if new_page != old_page and not b_data["completed"] and new_page > 0:
                record_activity(
                    db=db,
                    user_id=conn.user_id,
                    library_item_id=item.id,
                    provider_connection_id=conn.id,
                    event_type="komga_progress_changed",
                    title=f"Reading progress updated on {item.title} - {book.title} (page {old_page} → {new_page})",
                    source_provider="komga",
                    provenance="observed",
                    occurred_at=last_read or datetime.now(timezone.utc),
                    progress_before={"page": old_page},
                    progress_after={"page": new_page},
                    dedup_key=f"komga_prog_{k_book_id}_{old_page}_{new_page}",
                )
            rp.provider_completed = b_data["completed"]
            rp.provider_page = new_page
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
