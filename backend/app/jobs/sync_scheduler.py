import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.core import ProviderConnection
from app.services.sync_service import run_provider_sync


async def sync_scheduler_loop(stop_event: asyncio.Event):
    settings = get_settings()
    interval = max(15, settings.NEXUS_SYNC_CHECK_INTERVAL_SECONDS)
    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                now = datetime.now(timezone.utc)
                conns = db.scalars(
                    select(ProviderConnection).where(
                        ProviderConnection.is_enabled.is_(True),
                        ProviderConnection.is_disconnected.is_(False),
                    )
                ).all()
                for conn in conns:
                    if conn.sync_interval_minutes <= 0:
                        continue
                    due = conn.last_sync_at is None or (
                        conn.last_sync_at.replace(tzinfo=timezone.utc)
                        + timedelta(minutes=conn.sync_interval_minutes)
                        <= now
                    )
                    if due:
                        await run_provider_sync(db, conn, sync_mode="incremental")
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
