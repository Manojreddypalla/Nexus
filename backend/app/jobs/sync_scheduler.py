import asyncio
from datetime import datetime, timedelta, timezone
from typing import Set

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.core import ProviderConnection, UserPreference
from app.services.sync_service import SyncAlreadyRunning, run_provider_sync

_running_connections: Set[str] = set()


async def sync_scheduler_loop(stop_event: asyncio.Event):
    """Persistent backend scheduler running independently of browser sessions.

    Prevents overlapping jobs per connection and applies exponential backoff on failures.
    """
    settings = get_settings()
    interval = max(15, settings.NEXUS_SYNC_CHECK_INTERVAL_SECONDS)
    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                now = datetime.now(timezone.utc)
                conns = db.scalars(
                    select(ProviderConnection).where(
                        ProviderConnection.is_enabled.is_(True),
                        ProviderConnection.is_paused.is_(False),
                        ProviderConnection.is_disconnected.is_(False),
                    )
                ).all()
                for conn in conns:
                    if conn.id in _running_connections or conn.sync_interval_minutes <= 0:
                        continue
                    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == conn.user_id))
                    if pref and not pref.global_sync_enabled:
                        continue
                    if conn.next_retry_at:
                        retry_at = conn.next_retry_at.replace(tzinfo=timezone.utc) if conn.next_retry_at.tzinfo is None else conn.next_retry_at
                        if now < retry_at:
                            continue
                    due = conn.last_sync_at is None or (
                        (conn.last_sync_at.replace(tzinfo=timezone.utc) if conn.last_sync_at.tzinfo is None else conn.last_sync_at)
                        + timedelta(minutes=conn.sync_interval_minutes)
                        <= now
                    )
                    if due:
                        _running_connections.add(conn.id)
                        try:
                            await run_provider_sync(db, conn, sync_mode="incremental")
                        except SyncAlreadyRunning:
                            pass
                        except Exception:
                            db.rollback()
                        finally:
                            _running_connections.discard(conn.id)
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
