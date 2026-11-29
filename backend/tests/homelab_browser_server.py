"""Disposable browser QA with recorded telemetry and fake SSH operations.

Run from backend: python tests/homelab_browser_server.py --snapshot <json>.
Login: smoke / nexus-browser-test-only. No production DB or remote commands.
The snapshot is operator-supplied test input, never loaded by the application.
"""
import argparse
import copy
import hashlib
import json
import os
import secrets
import shlex
import sys
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args()
    payload = json.loads(args.snapshot.read_text(encoding="utf-8")) if args.snapshot else {}
    with TemporaryDirectory(prefix="nexus-homelab-browser-qa-") as temporary:
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(temporary) / 'qa.db'}"
        os.environ["NEXUS_STORAGE_DIR"] = temporary
        os.environ["NEXUS_SECRET_KEY"] = secrets.token_urlsafe(48)
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import uvicorn
        from fastapi import HTTPException
        from fastapi.responses import FileResponse
        from fastapi.staticfiles import StaticFiles
        from app.api import homelab
        from app.core.database import Base, SessionLocal, engine, get_db
        from app.core.security import encrypt_secret, hash_password
        from app.main import app
        from app.models.core import User
        from app.models.homelab import AvailabilityMonitor, AvailabilitySample, HostSample, ManagedHost

        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            user = User(username="smoke", password_hash=hash_password("nexus-browser-test-only"))
            db.add(user)
            db.flush()
            if payload:
                host = ManagedHost(user_id=user.id, name="UI QA · HP T630 snapshot", hostname="fixture.invalid", username="qa", port=22,
                    host_key_fingerprint="SHA256:" + "a" * 43, encrypted_credentials=encrypt_secret('{"password":"test-only"}'),
                    snapshot_json=payload["snapshot"], status="online", management_enabled=True, terminal_enabled=False,
                    last_success_at=datetime.now(timezone.utc), config_json={"intervals": homelab.INTERVALS, "retention_days": 14, "allowed_services": ["smbd.service"]})
                db.add(host)
                db.flush()
                for sample in payload.get("history", []):
                    db.add(HostSample(host_id=host.id, category=sample["category"], observed_at=datetime.fromisoformat(sample["observed_at"]), data_json=sample["data"]))
                for original in payload.get("monitors", []):
                    monitor = AvailabilityMonitor(user_id=user.id, host_id=host.id, name=original["name"], url="http://fixture.invalid", kind="http", status=original["status"], last_checked_at=datetime.now(timezone.utc))
                    db.add(monitor)
                    db.flush()
                    db.add(AvailabilitySample(monitor_id=monitor.id, observed_at=datetime.now(timezone.utc), status=original["status"], latency_ms=original.get("latency_ms")))
            db.commit()

        mutations = {}
        samba_shares = {}
        async def fake_refresh(db, host, force=False):
            data = copy.deepcopy(host.snapshot_json)
            now = datetime.now(timezone.utc)
            for row in data.get("docker", {}).get("containers", []):
                if row["id"] in mutations:
                    row["state"] = {"start": "running", "restart": "running", "unpause": "running", "pause": "paused", "stop": "exited"}[mutations[row["id"]]]
            for row in data.get("services", {}).get("services", []):
                if row["name"] in mutations:
                    row["active"] = "inactive" if mutations[row["name"]] == "stop" else "active"
            if host.id in samba_shares:
                data.setdefault("smb", {})["shares"] = copy.deepcopy(samba_shares[host.id])
            data.setdefault("timestamps", {}).update({"docker": now.isoformat(), "services": now.isoformat(), "smb": now.isoformat()})
            host.snapshot_json, host.status, host.last_success_at = data, "online", now
            db.commit()

        def fake_run(host, credentials, command, input_text=None, timeout=45):
            words = shlex.split(command)
            if words[0] == "docker" and words[1] in ("start", "stop", "restart", "pause", "unpause"):
                mutations[words[-1]] = words[1]
            elif words[0] == "sudo" and "systemctl" in words:
                mutations[words[-1]] = words[-2]
            return 0, "UI QA: simulated output; no remote server was contacted.\n", ""

        async def fake_samba(host, request):
            from app.services.ssh_manager import SSHFailure
            shares = samba_shares.setdefault(host.id, copy.deepcopy(host.snapshot_json.get("smb", {}).get("shares", [])))
            fingerprint = hashlib.sha256(json.dumps(shares, sort_keys=True).encode()).hexdigest()
            if request["operation"] == "inspect":
                return {"mounts": [{"target": "/media/qa-drive", "source": "/dev/test", "fstype": "ext4"}], "users": ["qa"], "shares": shares, "configuration_hash": fingerprint}
            share = {key: request[key] for key in ("name", "path", "username", "read_only")}
            if share["username"] != "qa" or not (share["path"] == "/media/qa-drive" or share["path"].startswith("/media/qa-drive/")):
                raise SSHFailure("invalid_share", "Choose the fixture mounted drive and Samba account")
            if any(existing["name"].casefold() == share["name"].casefold() for existing in shares):
                raise SSHFailure("invalid_share", "A share with this name already exists")
            if request["operation"] == "preview":
                return {"share": share, "configuration_hash": fingerprint}
            if request["configuration_hash"] != fingerprint:
                raise SSHFailure("changed_configuration", "Configuration changed; review again")
            shares.append({"name": share["name"], "path": share["path"], "read only": "Yes" if share["read_only"] else "No", "accessible": True})
            return {"verified": True, "configuration_verified": True, "client_access_verified": False, "share": share, "backup": "fixture-only"}

        class Channel:
            closed = False
            sent = False
            def recv_ready(self): return not self.sent
            def recv_stderr_ready(self): return False
            def recv(self, size):
                self.sent = True
                return b"UI QA live log: no remote server was contacted.\n"
            def exit_status_ready(self): return self.sent
            def close(self): self.closed = True

        class Client:
            def exec_command(self, *args, **kwargs): return None, SimpleNamespace(channel=Channel()), None

        async def fake_check(db, monitor):
            monitor.last_checked_at = datetime.now(timezone.utc)
            db.add(AvailabilitySample(monitor_id=monitor.id, observed_at=monitor.last_checked_at, status=monitor.status, latency_ms=1))
            db.commit()

        homelab.refresh_host = fake_refresh
        homelab.check_monitor = fake_check
        homelab.probe_key = lambda *args: {"fingerprint": "SHA256:" + "a" * 43, "key_type": "test-only"}
        homelab.ssh_manager.run = fake_run
        homelab.samba_operation = fake_samba
        homelab.ssh_manager.connect = lambda *args: (Client(), threading.RLock())
        @asynccontextmanager
        async def no_background_workers(_):
            yield
        app.router.lifespan_context = no_background_workers
        dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
        @app.get("/{path:path}")
        def frontend(path: str):
            if path.startswith("api/"):
                raise HTTPException(status_code=404)
            return FileResponse(dist / "favicon.svg" if path == "favicon.svg" else dist / "index.html")
        try:
            uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
