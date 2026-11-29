import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from test_nexus import client, test_db, _register_and_auth
from app.core.security import decrypt_secret, encrypt_secret
from app.models.core import LibraryItem, ProviderConnection, User
from app.models.gaming import Game
from app.models.homelab import AvailabilitySample, ManagedHost, ManagementAudit
from app.models.provider_gaming import GameProviderOwnership, ProviderSyncLease
from app.providers.epic import EpicError, EpicProvider
from app.services.sync_service import SyncAlreadyRunning, run_provider_sync
from app.services.ssh_manager import PinnedKey, SSHFailure, management_command


@pytest.mark.asyncio
async def test_legendary_worker_url_is_real_and_headless():
    result = await EpicProvider().worker("login_url")
    assert result["url"].startswith("https://www.epicgames.com/id/login")
    assert result["resource_metrics"]["cpu_seconds"] >= 0


@pytest.mark.asyncio
async def test_epic_normalizes_nullable_catalog_fields(monkeypatch):
    async def worker(self, operation, **kwargs):
        return {"records": [{"appName": "app", "namespace": "ns", "catalogItemId": "base", "acquisitionDate": "2020-09-17T16:33:30Z"}],
                "catalogs": {"app": {"title": "Owned Game", "categories": None, "mainGameItem": None, "keyImages": None, "customAttributes": {"com.epicgames.app.publisherName": {"value": "Verified Publisher"}}}},
                "assets": None, "playtime": None, "achievements": {}}
    monkeypatch.setattr(EpicProvider, "worker", worker)
    result = await EpicProvider().fetch_library()
    assert result[0]["title"] == "Owned Game"
    assert result[0]["playtime_seconds"] is None
    assert result[0]["raw"]["dlc"] == []
    assert result[0]["publisher"] == "Verified Publisher"
    assert result[0]["acquired_at"] == "2020-09-17T16:33:30Z"


def test_epic_auth_attempt_one_use_encrypted_and_disconnect(client, test_db, monkeypatch):
    headers = _register_and_auth(client, "epic_owner")
    async def worker(self, operation, **kwargs):
        if operation == "login_url":
            return {"url": "https://www.epicgames.com/id/login"}
        return {"credentials": {"access_token": "ACCESS_SECRET", "refresh_token": "REFRESH_SECRET", "account_id": "epic1"},
                "account": {"id": "epic1", "display_name": "Owner"}}
    monkeypatch.setattr(EpicProvider, "worker", worker)
    assert client.post("/api/v1/providers/epic/auth/start", json={}).status_code == 401
    start = client.post("/api/v1/providers/epic/auth/start", json={}, headers=headers).json()
    result = client.post("/api/v1/providers/epic/auth/complete", json={"attempt": start["attempt"], "code": '{"authorizationCode":"ONE_USE_CODE"}'}, headers=headers)
    assert result.status_code == 200
    conn_id = result.json()["id"]
    assert "SECRET" not in result.text
    assert client.patch(f"/api/v1/providers/{conn_id}", headers=headers, json={"config_json": {"account": {"id": "other"}}}).status_code == 400
    preferences = client.patch(f"/api/v1/providers/{conn_id}", headers=headers, json={"config_json": {"fetch_achievements": False}})
    assert preferences.status_code == 200 and preferences.json()["config_json"]["account"]["id"] == "epic1"
    assert client.post("/api/v1/providers/epic/auth/complete", json={"attempt": start["attempt"], "code": "again"}, headers=headers).status_code == 400
    factory, _, _ = test_db
    with factory() as db:
        conn = db.get(ProviderConnection, conn_id)
        assert conn.sync_interval_minutes == 360
        assert "REFRESH_SECRET" not in conn.encrypted_credentials
        assert json.loads(decrypt_secret(conn.encrypted_credentials))["refresh_token"] == "REFRESH_SECRET"
        assert "ONE_USE_CODE" not in json.dumps(conn.config_json)
    listed = client.get("/api/v1/providers", headers=headers)
    assert "ACCESS_SECRET" not in listed.text and "REFRESH_SECRET" not in listed.text
    disconnected = client.post(f"/api/v1/providers/{conn_id}/disconnect", headers=headers)
    assert disconnected.status_code == 200
    with factory() as db:
        assert db.get(ProviderConnection, conn_id).encrypted_credentials == ""


class FakeEpic(EpicProvider):
    async def prepare(self):
        self.credentials = {"refresh_token": "ROTATED_SECRET", "access_token": "NEW_ACCESS"}
        return {"credentials": self.credentials, "account": {"id": "epic1", "display_name": "Owner"}}

    async def fetch_library(self):
        return [
            {"external_id": "app1", "media_type": "game", "title": "Shared Game", "playtime_seconds": 3600,
             "namespace": "ns", "raw": {"catalog": {"title": "Shared Game"}, "library": {"appName": "app1"}}},
            {"external_id": "app2", "media_type": "game", "title": "Unknown Time", "playtime_seconds": None,
             "namespace": "ns", "raw": {"catalog": {"title": "Unknown Time"}, "library": {"appName": "app2"}}},
        ]


@pytest.mark.asyncio
async def test_epic_owned_library_dedup_playtime_and_unknown(client, test_db):
    headers = _register_and_auth(client, "epic_sync")
    shared_id = client.post("/api/v1/library", headers=headers, json={"media_type": "game", "title": "Shared Game", "source": "steam"}).json()["id"]
    factory, _, _ = test_db
    with factory() as db:
        user = db.scalar(select(User))
        game = db.get(Game, shared_id)
        game.steam_playtime_seconds = 7200
        conn = ProviderConnection(user_id=user.id, provider_type="epic", name="Epic", config_json={})
        db.add(conn)
        db.commit()
        first = await run_provider_sync(db, conn, provider_instance=FakeEpic())
        assert first.status == "completed"
        assert db.query(LibraryItem).count() == 2
        assert db.query(GameProviderOwnership).count() == 2
        assert db.get(Game, shared_id).effective_playtime_seconds == 7200  # no overlapping aggregate sum
        again = await run_provider_sync(db, conn, provider_instance=FakeEpic())
        assert again.status == "completed"
        assert db.query(LibraryItem).count() == 2
        assert db.query(ProviderSyncLease).count() == 0
        conn_id = conn.id
    epic = client.get("/api/v1/library?media_type=game&source=epic", headers=headers).json()
    assert epic["total"] == 2
    shared = next(x for x in epic["items"] if x["id"] == shared_id)
    assert set(shared["sources"]) == {"steam", "epic"}
    unknown = next(x for x in epic["items"] if x["title"] == "Unknown Time")
    assert unknown["game"]["playtime_available"] is False
    stats = client.get(f"/api/v1/providers/epic/{conn_id}/status", headers=headers).json()
    assert stats["games_with_playtime"] == 1
    assert stats["imported_playtime_seconds"] == 3600
    dashboard = client.get("/api/v1/analytics/dashboard", headers=headers).json()
    assert dashboard["gaming"]["total_games"] == 2
    assert dashboard["gaming"]["total_playtime_seconds"] == 7200
    assert dashboard["gaming"]["unknown_playtime_games"] == 1
    assert dashboard["gaming"]["unplayed"] == 0


@pytest.mark.asyncio
async def test_epic_rotation_survives_library_failure_and_lease_blocks_overlap(client, test_db):
    _register_and_auth(client, "epic_failure")
    class FailedEpic(FakeEpic):
        async def fetch_library(self):
            raise EpicError("provider_unavailable", "Epic is temporarily unavailable")
    factory, _, _ = test_db
    with factory() as db:
        user = db.scalar(select(User))
        conn = ProviderConnection(user_id=user.id, provider_type="epic", name="Epic")
        db.add(conn)
        db.commit()
        job = await run_provider_sync(db, conn, provider_instance=FailedEpic())
        assert job.status == "failed"
        assert json.loads(decrypt_secret(conn.encrypted_credentials))["refresh_token"] == "ROTATED_SECRET"
        db.add(ProviderSyncLease(connection_id=conn.id, token="other", expires_at=datetime.now(timezone.utc) + timedelta(minutes=5)))
        db.commit()
        with pytest.raises(SyncAlreadyRunning):
            await run_provider_sync(db, conn, provider_instance=FakeEpic())


def make_host(client, headers):
    return client.post("/api/v1/homelab/hosts", headers=headers, json={"name": "Test host", "hostname": "192.168.1.96", "username": "fixture", "password": "SSH_SECRET", "host_key_fingerprint": "SHA256:" + "a" * 43})


def test_homelab_secrets_permissions_and_settings(client, test_db):
    headers = _register_and_auth(client, "host_owner")
    assert client.get("/api/v1/homelab/hosts").status_code == 401
    saved = make_host(client, headers)
    assert saved.status_code == 201
    assert "SSH_SECRET" not in saved.text and "encrypted_credentials" not in saved.text
    host_id = saved.json()["id"]
    assert saved.json()["management_enabled"] is False
    assert saved.json()["terminal_enabled"] is False
    assert client.patch(f"/api/v1/homelab/hosts/{host_id}", json={"management_enabled": True}).status_code == 401
    assert client.patch(f"/api/v1/homelab/hosts/{host_id}", headers=headers, json={"management_enabled": True}).status_code == 200
    assert client.patch(f"/api/v1/homelab/hosts/{host_id}", headers=headers, json={"config_json": {"intervals": {"docker": 1}}, "current_password": "securepassword123"}).status_code == 422
    for config in ({"intervals": []}, {"allowed_services": [123]}, {"alerts_enabled": "yes"}):
        assert client.patch(f"/api/v1/homelab/hosts/{host_id}", headers=headers, json={"config_json": config, "current_password": "securepassword123"}).status_code == 422
    factory, _, _ = test_db
    with factory() as db:
        host = db.get(ManagedHost, host_id)
        assert "SSH_SECRET" not in host.encrypted_credentials
        assert json.loads(decrypt_secret(host.encrypted_credentials))["password"] == "SSH_SECRET"


@pytest.mark.parametrize("kind,target,action", [
    ("container", "abc; reboot", "stop"), ("container", "a" * 64, "rm"),
    ("service", "ssh.service", "stop"), ("service", "docker.service", "restart"),
    ("service", "smbd.service; reboot", "restart"), ("service", "unknown.service", "restart"),
])
def test_fixed_commands_reject_injection_and_critical_services(kind, target, action):
    with pytest.raises(ValueError):
        management_command(kind, target, action, ["ssh.service", "docker.service", "smbd.service"])


def test_management_confirmation_replay_and_observed_state(client, test_db, monkeypatch):
    from app.api import homelab
    headers = _register_and_auth(client, "actions_owner")
    host_id = make_host(client, headers).json()["id"]
    factory, _, _ = test_db
    container = "a" * 64
    with factory() as db:
        host = db.get(ManagedHost, host_id)
        host.management_enabled = True
        host.snapshot_json = {"docker": {"containers": [{"id": container, "name": "fixture", "state": "running"}]}}
        db.commit()
    body = {"kind": "container", "target": container, "action": "stop", "confirmed": False}
    assert client.post(f"/api/v1/homelab/hosts/{host_id}/actions/approve", json={**body, "confirmed": True}).status_code == 401
    assert client.post(f"/api/v1/homelab/hosts/{host_id}/containers/{container}/action", headers=headers, json={"action": "stop"}).status_code == 400
    assert client.post(f"/api/v1/homelab/hosts/{host_id}/actions/approve", headers=headers, json=body).status_code == 400
    body["confirmed"] = True
    ticket = client.post(f"/api/v1/homelab/hosts/{host_id}/actions/approve", headers=headers, json=body).json()["approval"]
    calls = []
    def fake_run(host, secret, command):
        calls.append(command)
        return 0, "", ""
    async def fake_refresh(db, host, force=False):
        host.status = "online"
        host.last_success_at = datetime.now(timezone.utc)
        host.snapshot_json = {"docker": {"containers": [{"id": container, "name": "fixture", "state": "exited"}]}, "timestamps": {"docker": datetime.now(timezone.utc).isoformat()}}
    monkeypatch.setattr(homelab.ssh_manager, "run", fake_run)
    monkeypatch.setattr(homelab, "refresh_host", fake_refresh)
    execute = {k: body[k] for k in ("kind", "target", "action")}
    execute["approval"] = ticket
    done = client.post(f"/api/v1/homelab/hosts/{host_id}/actions/execute", headers=headers, json=execute)
    assert done.status_code == 200 and done.json()["verified"] is True
    assert calls == [f"docker stop {container}"]
    assert client.post(f"/api/v1/homelab/hosts/{host_id}/actions/execute", headers=headers, json=execute).status_code == 403
    with factory() as db:
        assert db.query(ManagementAudit).count() == 1
    async def stale_refresh(db, host, force=False):
        pass
    monkeypatch.setattr(homelab, "refresh_host", stale_refresh)
    # A cached expected state is not proof that a new operation succeeded.
    stale = client.post(f"/api/v1/homelab/hosts/{host_id}/containers/{container}/action", headers=headers,
                        json={"action": "stop", "confirmed": True})
    assert stale.status_code == 502


def test_pinned_key_rejects_unknown_server():
    class Key:
        def asbytes(self):
            return b"unexpected server key"
    with pytest.raises(SSHFailure) as error:
        PinnedKey("SHA256:" + "a" * 43).missing_host_key(None, "server", Key())
    assert error.value.status == "host_key_mismatch"


def test_terminal_uses_owner_session_without_repeated_password(client, test_db, monkeypatch):
    from types import SimpleNamespace
    from starlette.websockets import WebSocketDisconnect
    from app.api import homelab
    from app.core.security import create_access_token

    headers = _register_and_auth(client, "terminal_owner")
    host_id = make_host(client, headers).json()["id"]
    factory, _, _ = test_db
    monkeypatch.setattr(homelab, "SessionLocal", factory)
    calls = []

    class Channel:
        closed = False

        def recv_ready(self):
            return True

        def recv(self, count):
            self.closed = True
            return b"session connected"

        def close(self):
            self.closed = True

    def connect(host, secret):
        calls.append(host.id)
        return SimpleNamespace(invoke_shell=lambda **kwargs: Channel()), None

    monkeypatch.setattr(homelab.ssh_manager, "connect", connect)
    with factory() as db:
        host = db.get(ManagedHost, host_id)
        host.terminal_enabled = True
        other = User(username="other_owner", password_hash="unused", is_active=True)
        db.add(other)
        db.commit()
        other_token = create_access_token(other.id)

    path = f"/api/v1/homelab/hosts/{host_id}/terminal"
    for token in ("invalid", other_token):
        with client.websocket_connect(path) as socket:
            socket.send_json({"token": token})
            with pytest.raises(WebSocketDisconnect) as rejected:
                socket.receive_text()
            assert rejected.value.code == 1008
    other_headers = {"Authorization": f"Bearer {other_token}"}
    assert client.patch(f"/api/v1/homelab/hosts/{host_id}", headers=other_headers,
                        json={"management_enabled": True}).status_code == 404
    assert client.post(f"/api/v1/homelab/hosts/{host_id}/actions/approve", headers=other_headers,
                       json={"kind": "container", "target": "a" * 64, "action": "stop", "confirmed": True}).status_code == 404
    assert calls == []
    with client.websocket_connect(path) as socket:
        socket.send_json({"token": headers["Authorization"].split()[1]})
        assert socket.receive_text() == "session connected"
    assert calls == [host_id]
    with factory() as db:
        audit = db.query(ManagementAudit).filter_by(action="terminal:open").one()
        assert audit.result_json == {"session_authenticated": True}
        host = db.get(ManagedHost, host_id)
        host.terminal_enabled = False
        db.commit()
    with client.websocket_connect(path) as socket:
        socket.send_json({"token": headers["Authorization"].split()[1]})
        with pytest.raises(WebSocketDisconnect) as rejected:
            socket.receive_text()
        assert rejected.value.code == 1008
    assert calls == [host_id]


def test_ssh_live_streams_are_bounded_and_released():
    from app.services.ssh_manager import SSHManager
    manager = SSHManager()
    first, second = manager.reserve_stream("host"), manager.reserve_stream("host")
    with pytest.raises(SSHFailure):
        manager.reserve_stream("host")
    first()
    replacement = manager.reserve_stream("host")
    second()
    replacement()
    assert manager.stream_counts == {}


def test_unmeasured_availability_is_unknown(client, test_db):
    headers = _register_and_auth(client, "monitor_owner")
    result = client.post("/api/v1/homelab/monitors", headers=headers, json={"name": "Web", "url": "http://192.168.1.96:25600", "kind": "http"})
    assert result.status_code == 201
    monitor = client.get("/api/v1/homelab/monitors", headers=headers).json()[0]
    assert monitor["status"] == "unknown" and monitor["availability_percent"] is None
    assert client.post("/api/v1/homelab/monitors", headers=headers, json={"name": "Unsafe", "url": "http://user:password@192.168.1.96", "kind": "http"}).status_code == 422
    factory, _, _ = test_db
    now = datetime.now(timezone.utc)
    with factory() as db:
        for i, state in enumerate(("online", "unreachable", "degraded", "online")):
            db.add(AvailabilitySample(monitor_id=monitor["id"], observed_at=now - timedelta(minutes=4-i), status=state, latency_ms=10+i))
        db.commit()
    measured = client.get("/api/v1/homelab/monitors", headers=headers).json()[0]
    assert measured["availability_percent"] == 50
    assert len(measured["outages"]) == 1
    assert measured["last_success_at"] is not None
    history = client.get(f"/api/v1/homelab/monitors/{monitor['id']}/history", headers=headers)
    assert [x["status"] for x in history.json()] == ["online", "unreachable", "degraded", "online"]
    assert client.get(f"/api/v1/homelab/monitors/{monitor['id']}/history?hours=721", headers=headers).status_code == 422


def test_epic_catalog_and_achievements_have_independent_cache(monkeypatch):
    from app.providers import legendary_worker
    calls = []
    class Session:
        def get(self, *args, **kwargs):
            class Response:
                def raise_for_status(self):
                    pass
                def json(self):
                    return []
            return Response()
        def close(self):
            pass
    class API:
        _library_host = "fixture.invalid"
        session = unauth_session = Session()
        def __init__(self, **kwargs):
            pass
        def resume_session(self, session):
            return session
        def get_library_items(self, **kwargs):
            return [{"appName": "app", "namespace": "ns", "catalogItemId": "item"}]
        def get_game_assets(self):
            return []
        def get_user_entitlements_full(self):
            return []
        def get_game_info(self, *args):
            calls.append("catalog")
            return {"title": "Game"}
        def get_game_achievements_user(self, *args):
            calls.append("achievements")
            return {"data": {}}
        def get_user_cloud_saves(self):
            return {"files": {"game/save.manifest": {"lastModified": "2026-11-27T12:00:00Z", "size": 123, "readLink": "https://fixture.invalid/?token=PRIVATE_SIGNED_TOKEN"}}}
    monkeypatch.setattr(legendary_worker, "EPCAPI", API)
    stamp = "2026-11-27T12:00:00+00:00"
    payload = {"operation": "library", "credentials": {"account_id": "account"}, "fetch_achievements": True,
               "fetch_cloud_metadata": True,
               "catalog_cache": {"app": {"data": {"title": "Cached Game"}, "fetched_at": stamp}}}
    first = legendary_worker.run(payload)
    assert calls == ["achievements"]
    assert first["fetched_at"]["catalog"]["app"] == stamp
    assert first["fetched_at"]["achievements"]["app"] != stamp
    assert first["cloud_metadata"] == [{"filename": "game/save.manifest", "lastModified": "2026-11-27T12:00:00Z", "size": 123}]
    assert "PRIVATE_SIGNED_TOKEN" not in json.dumps(first)
    payload["achievement_cache"] = {"app": {"data": first["achievements"]["app"], "fetched_at": first["fetched_at"]["achievements"]["app"]}}
    second = legendary_worker.run(payload)
    assert calls == ["achievements"]
    assert second["catalogs"]["app"]["title"] == "Cached Game"
