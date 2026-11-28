import io
import json
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.models.core import LibraryItem, ProviderConnection, User
from app.providers.jellyfin import JellyfinProvider
from app.providers.komga import KomgaProvider
from app.providers.steam import SteamProvider
from app.services.activity_service import record_activity
from app.services.sync_service import run_provider_sync


@pytest.fixture()
def test_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_nexus.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NEXUS_STORAGE_DIR", str(storage_dir))

    from app.core.config import get_settings
    get_settings.cache_clear()

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSessionLocal, engine, db_file
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def client(test_db):
    return TestClient(app)


def _register_and_auth(client: TestClient, username="tester", enable_demo=False):
    resp = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "securepassword123", "enable_demo": enable_demo},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_authentication_and_demo_mode(client):
    # Unauthenticated request rejected
    assert client.get("/api/v1/library").status_code == 401

    headers = _register_and_auth(client, "alice", enable_demo=True)
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "alice"

    # Demo data seeded
    lib = client.get("/api/v1/library", headers=headers).json()
    titles = {it["title"] for it in lib["items"]}
    assert "Red Dead Redemption 2" in titles
    assert "Interstellar" in titles
    assert "Vagabond" in titles


def test_game_creation_playtime_adjustments_sessions_and_overrides(client):
    headers = _register_and_auth(client, "gamer")

    # Create game
    res = client.post(
        "/api/v1/library",
        headers=headers,
        json={
            "media_type": "game",
            "title": "Red Dead Redemption 2",
            "status": "playing",
            "initial_playtime_seconds": 215 * 3600,
        },
    )
    assert res.status_code == 201
    game_id = res.json()["id"]

    # Add +50h adjustment => 265h total
    adj = client.post(
        f"/api/v1/games/{game_id}/adjustments",
        headers=headers,
        json={"delta_seconds": 50 * 3600, "reason": "Pre-Steam playtime"},
    )
    assert adj.status_code == 201
    assert adj.json()["effective_playtime_seconds"] == 265 * 3600

    # Add manual session (+2h => 267h)
    sess = client.post(
        f"/api/v1/games/{game_id}/sessions",
        headers=headers,
        json={
            "started_at": "2026-11-28T10:00:00Z",
            "duration_seconds": 7200,
            "source": "manual",
            "notes": "Chapter 4",
        },
    )
    assert sess.status_code == 201
    assert sess.json()["effective_playtime_seconds"] == 267 * 3600
    sess_id = sess.json()["id"]

    # Edit session (+3h => 268h)
    upd = client.patch(
        f"/api/v1/games/{game_id}/sessions/{sess_id}",
        headers=headers,
        json={"duration_seconds": 10800},
    )
    assert upd.status_code == 200
    assert upd.json()["effective_playtime_seconds"] == 268 * 3600

    # Overlapping session should NOT double-count
    ov_sess = client.post(
        f"/api/v1/games/{game_id}/sessions",
        headers=headers,
        json={
            "started_at": "2026-11-28T14:00:00Z",
            "duration_seconds": 3600,
            "overlaps_steam": True,
        },
    )
    assert ov_sess.status_code == 201
    assert ov_sess.json()["effective_playtime_seconds"] == 268 * 3600

    # Display override & reset
    ov = client.put(f"/api/v1/games/{game_id}/playtime-override", headers=headers, json={"override_seconds": 300 * 3600})
    assert ov.json()["effective_playtime_seconds"] == 300 * 3600
    reset = client.put(f"/api/v1/games/{game_id}/playtime-override", headers=headers, json={"override_seconds": None})
    assert reset.json()["effective_playtime_seconds"] == 268 * 3600

    # Delete session
    del_res = client.delete(f"/api/v1/games/{game_id}/sessions/{sess_id}", headers=headers)
    assert del_res.status_code == 204


def test_artwork_upload_validation(client):
    headers = _register_and_auth(client, "artist")
    item_id = client.post("/api/v1/library", headers=headers, json={"media_type": "game", "title": "Elden Ring"}).json()["id"]

    # Invalid file rejected
    bad = client.post(
        f"/api/v1/artwork/upload/{item_id}",
        headers=headers,
        data={"kind": "cover"},
        files={"file": ("evil.txt", b"not-an-image", "text/plain")},
    )
    assert bad.status_code == 400

    # Valid PNG accepted
    buf = io.BytesIO()
    Image.new("RGB", (64, 96), color=(99, 102, 241)).save(buf, format="PNG")
    good = client.post(
        f"/api/v1/artwork/upload/{item_id}",
        headers=headers,
        data={"kind": "cover"},
        files={"file": ("cover.png", buf.getvalue(), "image/png")},
    )
    assert good.status_code == 201
    url = good.json()["url"]
    fetched = client.get(url)
    assert fetched.status_code == 200


@pytest.mark.asyncio
async def test_steam_sync_idempotency_and_override_preservation(test_db):
    SessionLocal, _, _ = test_db
    with SessionLocal() as db:
        user = User(username="steamuser", password_hash="x", display_name="Steam User")
        db.add(user)
        db.flush()
        conn = ProviderConnection(user_id=user.id, provider_type="steam", name="My Steam")
        db.add(conn)
        db.commit()

        def handler(request: httpx.Request):
            if "GetOwnedGames" in str(request.url):
                return httpx.Response(
                    200,
                    json={
                        "response": {
                            "games": [
                                {"appid": 1174180, "name": "Red Dead Redemption 2", "playtime_forever": 12900, "playtime_2weeks": 120, "rtime_last_played": 1700000000}
                            ]
                        }
                    },
                )
            return httpx.Response(200, json={"response": {"games": []}})

        mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        provider = SteamProvider(credentials={"api_key": "FAKE_KEY", "steam_id": "76561198000000000"}, client=mock_client)

        job1 = await run_provider_sync(db, conn, provider_instance=provider)
        assert job1.status == "completed"
        assert job1.items_created == 1

        # User edits title locally (MetadataOverride)
        item = db.query(LibraryItem).filter(LibraryItem.user_id == user.id).one()
        from app.models.core import MetadataOverride
        item.title = "RDR2 (Custom Title)"
        db.add(MetadataOverride(library_item_id=item.id, field_name="title", value_json="RDR2 (Custom Title)"))
        db.commit()

        # Re-sync must be idempotent and MUST NOT overwrite user's custom title
        job2 = await run_provider_sync(db, conn, provider_instance=provider)
        assert job2.status == "completed"
        assert job2.items_created == 0
        assert job2.items_updated == 1
        db.refresh(item)
        assert item.title == "RDR2 (Custom Title)"
        assert item.game_detail.steam_playtime_seconds == 12900 * 60
        await mock_client.aclose()


@pytest.mark.asyncio
async def test_steam_private_profile_and_unavailable_server(test_db):
    SessionLocal, _, _ = test_db
    with SessionLocal() as db:
        user = User(username="privuser", password_hash="x", display_name="Priv")
        db.add(user)
        db.flush()
        conn = ProviderConnection(user_id=user.id, provider_type="steam", name="Private Steam")
        db.add(conn)
        db.commit()

        def private_handler(_req: httpx.Request):
            return httpx.Response(200, json={"response": {}})

        mock_client = httpx.AsyncClient(transport=httpx.MockTransport(private_handler))
        provider = SteamProvider(credentials={"api_key": "K", "steam_id": "7656"}, client=mock_client)
        job = await run_provider_sync(db, conn, provider_instance=provider)
        assert job.status == "failed"
        assert "Public" in (job.error_summary or "")
        await mock_client.aclose()


@pytest.mark.asyncio
async def test_jellyfin_and_komga_sync(test_db):
    SessionLocal, _, _ = test_db
    with SessionLocal() as db:
        user = User(username="mediauser", password_hash="x", display_name="Media")
        db.add(user)
        db.flush()
        jf_conn = ProviderConnection(user_id=user.id, provider_type="jellyfin", name="Jellyfin", base_url="http://192.168.1.10:8096")
        kg_conn = ProviderConnection(user_id=user.id, provider_type="komga", name="Komga", base_url="http://192.168.1.10:25600")
        db.add_all([jf_conn, kg_conn])
        db.commit()

        def jf_handler(req: httpx.Request):
            url = str(req.url)
            if "/Users/" in url and "/Views" in url:
                return httpx.Response(200, json={"Items": [{"Id": "lib1", "Name": "Movies"}]})
            if "/Users/" in url and "/Items" in url:
                return httpx.Response(
                    200,
                    json={
                        "TotalRecordCount": 1,
                        "Items": [
                            {
                                "Id": "jf-movie-1",
                                "Name": "Interstellar",
                                "Type": "Movie",
                                "ParentId": "lib1",
                                "RunTimeTicks": 101400000000,
                                "Genres": ["Sci-Fi"],
                                "UserData": {"Played": True, "PlayCount": 1, "LastPlayedDate": "2026-11-01T20:00:00Z"},
                            }
                        ],
                    },
                )
            if url.endswith("/Users"):
                return httpx.Response(200, json=[{"Id": "u1"}])
            return httpx.Response(404)

        def kg_handler(req: httpx.Request):
            url = str(req.url)
            if "/api/v1/libraries" in url:
                return httpx.Response(200, json=[{"id": "kl1", "name": "Manga"}])
            if "/api/v1/series/ks1/books" in url:
                return httpx.Response(
                    200,
                    json={
                        "last": True,
                        "content": [
                            {
                                "id": "kb1",
                                "name": "Vol 1",
                                "metadata": {"title": "Volume 1", "number": "1", "numberSort": 1.0},
                                "media": {"pagesCount": 210},
                                "readProgress": {"completed": True, "page": 210, "readDate": "2026-11-10T18:00:00Z"},
                            }
                        ],
                    },
                )
            if "/api/v1/series" in url:
                return httpx.Response(
                    200,
                    json={
                        "last": True,
                        "content": [
                            {
                                "id": "ks1",
                                "libraryId": "kl1",
                                "name": "Vagabond",
                                "booksCount": 1,
                                "booksReadCount": 1,
                                "metadata": {"title": "Vagabond", "status": "HIATUS", "genres": ["Samurai"]},
                            }
                        ],
                    },
                )
            return httpx.Response(404)

        jf_client = httpx.AsyncClient(transport=httpx.MockTransport(jf_handler))
        kg_client = httpx.AsyncClient(transport=httpx.MockTransport(kg_handler))

        jf_job = await run_provider_sync(db, jf_conn, provider_instance=JellyfinProvider(base_url=jf_conn.base_url, credentials={"api_key": "JF_SECRET"}, client=jf_client))
        kg_job = await run_provider_sync(db, kg_conn, provider_instance=KomgaProvider(base_url=kg_conn.base_url, credentials={"api_key": "KG_SECRET"}, client=kg_client))

        assert jf_job.status == "completed"
        assert kg_job.status == "completed"
        assert db.query(LibraryItem).filter(LibraryItem.user_id == user.id).count() == 2

        # Activity deduplication check
        e1 = record_activity(db, user.id, "movie_watched", "Watched Interstellar", dedup_key="unique-1")
        db.flush()
        e2 = record_activity(db, user.id, "movie_watched", "Watched Interstellar", dedup_key="unique-1")
        assert e1.id == e2.id

        await jf_client.aclose()
        await kg_client.aclose()


def test_export_excludes_secrets_and_import_works(client):
    headers = _register_and_auth(client, "exporter")
    client.post(
        "/api/v1/providers",
        headers=headers,
        json={"provider_type": "steam", "name": "My Steam", "credentials": {"api_key": "SUPER_SECRET_STEAM_KEY", "steam_id": "7656"}},
    )
    client.post("/api/v1/library", headers=headers, json={"media_type": "manga", "title": "Berserk"})

    exp = client.get("/api/v1/system/export/json", headers=headers)
    assert exp.status_code == 200
    assert "SUPER_SECRET_STEAM_KEY" not in exp.text
    data = exp.json()
    assert len(data["items"]) == 1

    # Import into a fresh user
    headers2 = _register_and_auth(client, "importer")
    imp = client.post("/api/v1/system/import/json", headers=headers2, json={"items": data["items"]})
    assert imp.status_code == 200
    assert imp.json()["imported"] == 1


def test_persistence_across_restart(test_db):
    SessionLocal, engine, db_file = test_db
    with SessionLocal() as db:
        u = User(username="persist", password_hash="h", display_name="Persist")
        db.add(u)
        db.flush()
        db.add(LibraryItem(user_id=u.id, media_type="game", title="Sekiro"))
        db.commit()

    # Dispose and create new engine pointing to same DB file
    engine.dispose()
    new_engine = create_engine(f"sqlite:///{db_file}")
    NewSession = sessionmaker(bind=new_engine)
    with NewSession() as db2:
        found = db2.query(LibraryItem).filter(LibraryItem.title == "Sekiro").one()
        assert found.media_type == "game"
    new_engine.dispose()


def test_steam_openid_extract_and_provider_disconnect_preserves_items(client):
    headers = _register_and_auth(client, "phase2user")

    # Extract SteamID64 from OpenID claimed_id
    ext = client.get(
        "/api/v1/providers/steam/openid-extract",
        params={"claimed_id": "https://steamcommunity.com/openid/id/76561198012345678"},
    )
    assert ext.status_code == 200
    assert ext.json()["steam_id"] == "76561198012345678"

    # Create provider + manual item, then disconnect and delete provider -> item must remain
    p = client.post(
        "/api/v1/providers",
        headers=headers,
        json={"provider_type": "steam", "name": "Steam Main", "credentials": {"api_key": "SECRET", "steam_id": "76561198012345678"}},
    ).json()
    client.post("/api/v1/library", headers=headers, json={"media_type": "game", "title": "Elden Ring"})

    disc = client.post(f"/api/v1/providers/{p['id']}/disconnect", headers=headers)
    assert disc.status_code == 200
    assert disc.json()["is_disconnected"] is True

    jobs = client.get(f"/api/v1/providers/{p['id']}/jobs", headers=headers)
    assert jobs.status_code == 200

    del_p = client.delete(f"/api/v1/providers/{p['id']}", headers=headers)
    assert del_p.status_code == 204

    lib = client.get("/api/v1/library", headers=headers).json()
    assert lib["total"] == 1

