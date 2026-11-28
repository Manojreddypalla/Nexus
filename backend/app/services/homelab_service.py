import asyncio
import json
import weakref
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy import delete, select

from app.core.security import decrypt_secret, sanitize_log_message, validate_service_url
from app.models.homelab import AvailabilityMonitor, AvailabilitySample, HostSample, ManagedHost
from app.services.ssh_manager import SSHFailure, ssh_manager

INTERVALS = {"hardware": 30, "docker": 30, "services": 60, "storage": 300, "network": 30, "smb": 60, "health": 900}
_runtime_limits = weakref.WeakKeyDictionary()
_monitor_limits = weakref.WeakKeyDictionary()


def credentials(host):
    raw = decrypt_secret(host.encrypted_credentials)
    if not raw:
        raise SSHFailure("credentials_unavailable", "SSH credentials could not be decrypted with this backend configuration")
    return json.loads(raw)


async def refresh_host(db, host, force=False):
    # API refresh, scheduled collection and post-action verification share the
    # same limits. Separate loops (including tests) must not share asyncio locks.
    loop = asyncio.get_running_loop()
    limits, hosts = _runtime_limits.setdefault(loop, (asyncio.Semaphore(2), {}))
    lock = hosts.setdefault(host.id, asyncio.Lock())
    async with lock:
        async with limits:
            db.refresh(host)
            await _refresh_host(db, host, force)


async def _refresh_host(db, host, force=False):
    now = datetime.now(timezone.utc)
    config = host.config_json or {}
    snapshot = dict(host.snapshot_json or {})
    retry_at = snapshot.get("monitoring", {}).get("retry_at")
    if not force and retry_at and now < datetime.fromisoformat(retry_at):
        return
    timestamps = dict(snapshot.get("timestamps", {}))
    due = []
    for category, seconds in INTERVALS.items():
        if not config.get("features", {}).get(category, True):
            continue
        stamp = timestamps.get(category)
        interval = max(seconds, config.get("intervals", {}).get(category, seconds))
        if force or not stamp or (now - datetime.fromisoformat(stamp)).total_seconds() >= interval:
            due.append(category)
    if not due:
        return
    host.last_attempt_at = now
    try:
        result = await asyncio.to_thread(ssh_manager.discover, host, credentials(host), due)
        snapshot["collector_metrics"] = result.pop("_collector_metrics", None)
        for category, data in result.items():
            snapshot[category] = data
            timestamps[category] = now.isoformat()
            # Counter derivatives use actual elapsed time, never invented rates.
            if category == "network":
                previous = (host.snapshot_json or {}).get("network", {}).get("counters", {})
                previous_time = (host.snapshot_json or {}).get("timestamps", {}).get("network")
                if previous_time:
                    elapsed = (now - datetime.fromisoformat(previous_time)).total_seconds()
                    if elapsed > 0:
                        data["rates"] = {name: {key.replace("_bytes", "_bytes_per_second"): max(0, counters[key] - previous.get(name, {}).get(key, counters[key])) / elapsed for key in ("rx_bytes", "tx_bytes")} for name, counters in data.get("counters", {}).items()}
            history_data = data
            if category == "docker":
                history_data = {"containers": [{k: x.get(k) for k in ("id", "name", "state", "health", "stats")} for x in data.get("containers", [])]}
            elif category == "network":
                history_data = {k: data.get(k) for k in ("counters", "rates", "tailscale")}
            elif category == "services":
                history_data = {"services": [{k: x.get(k) for k in ("name", "active", "state")} for x in data.get("services", [])]}
            db.add(HostSample(host_id=host.id, observed_at=now, category=category, data_json=history_data))
        snapshot["timestamps"] = timestamps
        snapshot["monitoring"] = {"failures": 0, "retry_at": None}
        host.snapshot_json = snapshot
        host.status, host.last_error, host.last_success_at = "online", None, now
    except SSHFailure as exc:
        host.status, host.last_error = exc.status, str(exc)
        failures = snapshot.get("monitoring", {}).get("failures", 0) + 1
        snapshot["monitoring"] = {"failures": failures, "retry_at": (now + timedelta(seconds=min(900, 30 * 2 ** min(failures - 1, 5)))).isoformat()}
        host.snapshot_json = snapshot
    db.commit()


async def check_monitor(db, monitor):
    limit = _monitor_limits.setdefault(asyncio.get_running_loop(), asyncio.Semaphore(2))
    async with limit:
        await _check_monitor(db, monitor)


async def _check_monitor(db, monitor):
    import time
    start = time.monotonic()
    error, state = None, "online"
    try:
        if monitor.kind == "http":
            async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
                response = await client.get(validate_service_url(monitor.url))
                # Authenticated applications often return 401/403 while still available.
                if response.status_code >= 400 and response.status_code not in (401, 403):
                    state = "degraded"
        else:
            target = urlparse(monitor.url)
            _, writer = await asyncio.wait_for(asyncio.open_connection(target.hostname, target.port or 22), timeout=5)
            writer.close()
            await writer.wait_closed()
    except Exception:
        state, error = "unreachable", "Availability check timed out or connection failed"
    monitor.status, monitor.last_checked_at = state, datetime.now(timezone.utc)
    db.add(AvailabilitySample(monitor_id=monitor.id, observed_at=monitor.last_checked_at, status=state,
                              latency_ms=round((time.monotonic() - start) * 1000), error=error))
    db.commit()


async def homelab_tick():
    from app.core.database import SessionLocal
    # One collector per host and at most two hosts in flight; reuses SSH transports.
    async def one(host_id):
        with SessionLocal() as db:
            host = db.get(ManagedHost, host_id)
            if host:
                try:
                    await refresh_host(db, host)
                except Exception:
                    db.rollback()
    with SessionLocal() as db:
        ids = db.scalars(select(ManagedHost.id).where(ManagedHost.is_enabled.is_(True))).all()
    for start in range(0, len(ids), 2):
        await asyncio.gather(*(one(x) for x in ids[start:start + 2]))
    with SessionLocal() as db:
        now = datetime.now(timezone.utc)
        monitors = db.scalars(select(AvailabilityMonitor).where(AvailabilityMonitor.is_enabled.is_(True))).all()
        for monitor in monitors:
            stamp = monitor.last_checked_at
            if not stamp or (now - (stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp)).total_seconds() >= monitor.interval_seconds:
                await check_monitor(db, monitor)
        for host in db.scalars(select(ManagedHost)):
            retention = min(90, max(1, (host.config_json or {}).get("retention_days", 14)))
            db.execute(delete(HostSample).where(HostSample.host_id == host.id, HostSample.observed_at < now - timedelta(days=retention)))
        db.execute(delete(AvailabilitySample).where(AvailabilitySample.observed_at < now - timedelta(days=30)))
        db.commit()


async def homelab_loop(stop_event):
    while not stop_event.is_set():
        try:
            await homelab_tick()
        except Exception:
            # Failure is isolated from provider synchronization and API serving.
            import logging
            logging.getLogger(__name__).warning("Homelab monitoring cycle failed; retrying on the next cycle")
        try:
            await asyncio.wait_for(stop_event.wait(), 15)
        except asyncio.TimeoutError:
            pass
