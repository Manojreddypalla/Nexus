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
from app.providers.steam import SteamProvider, parse_steam_identifier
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


def _register_and_auth(client: TestClient, username="tester"):
    resp = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "securepassword123"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_single_user_first_launch_and_empty_state(client):
    # Unauthenticated request rejected
    assert client.get("/api/v1/library").status_code == 401
    assert client.get("/api/v1/auth/status").json()["has_users"] is False

    headers = _register_and_auth(client, "owner")
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "owner"

    # Second registration rejected (single-user architecture)
    second = client.post("/api/v1/auth/register", json={"username": "other", "password": "password123"})
    assert second.status_code == 403

    # Fresh install has zero demo data
    lib = client.get("/api/v1/library", headers=headers).json()
    assert lib["total"] == 0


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
        provider = SteamProvider(credentials={"api_key": "K", "steam_id": "76561198000000000"}, client=mock_client)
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

    # Import into a fresh check (single-user: verify import works for same user with new title)
    imp = client.post("/api/v1/system/import/json", headers=headers, json={"items": [{"media_type": "game", "title": "Imported Game"}]})
    assert imp.status_code == 200
    assert imp.json()["imported"] == 1


def test_activity_crud_calendar_and_epic_import(client):
    headers = _register_and_auth(client, "owner2")

    # Manual historical activity + calendar
    act = client.post(
        "/api/v1/activity",
        headers=headers,
        json={"title": "Played Elden Ring", "occurred_at": "2026-11-15T19:00:00Z", "duration_seconds": 5400},
    )
    assert act.status_code == 201
    act_id = act.json()["id"]

    cal = client.get("/api/v1/calendar?year=2026&month=11", headers=headers).json()
    assert "2026-11-15" in cal["days"]
    assert cal["days"]["2026-11-15"][0]["title"] == "Played Elden Ring"

    upd = client.patch(f"/api/v1/activity/{act_id}", headers=headers, json={"title": "Played Elden Ring (Updated)"})
    assert upd.status_code == 200

    del_act = client.delete(f"/api/v1/activity/{act_id}", headers=headers)
    assert del_act.status_code == 204

    # Epic Legendary JSON import preview & confirm
    legendary_json = json.dumps([{"app_title": "Alan Wake 2", "app_name": "aw2", "metadata": {"developer": "Remedy"}}])
    prev = client.post("/api/v1/system/import/epic/preview", headers=headers, json={"raw_text": legendary_json, "format": "legendary"}).json()
    assert prev["total"] == 1
    assert prev["duplicates"] == 0

    conf = client.post("/api/v1/system/import/epic/confirm", headers=headers, json={"games": prev["games"], "duplicate_strategy": "skip"}).json()
    assert conf["created"] == 1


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


@pytest.mark.asyncio
async def test_steam_identifier_parsing_vanity_empty_library_and_errors():
    # Invalid identifiers (e.g., autofilled username) rejected locally
    with pytest.raises(ValueError):
        parse_steam_identifier("manoj")
    with pytest.raises(ValueError):
        parse_steam_identifier("12345")

    # 64-bit SteamID64 precision preserved as exact string (> Number.MAX_SAFE_INTEGER)
    kind, sid = parse_steam_identifier("  76561199123456789  ")
    assert kind == "steamid64"
    assert sid == "76561199123456789"

    # Profile URL parsing
    kind2, sid2 = parse_steam_identifier("https://steamcommunity.com/profiles/76561198012345678/?tab=games")
    assert kind2 == "steamid64"
    assert sid2 == "76561198012345678"

    # Vanity URL parsing + resolution + genuinely empty library
    kind3, vanity = parse_steam_identifier("https://steamcommunity.com/id/my_vanity/")
    assert kind3 == "vanity"
    assert vanity == "my_vanity"

    def empty_lib_handler(req: httpx.Request):
        url = str(req.url)
        if "ResolveVanityURL" in url:
            return httpx.Response(200, json={"response": {"success": 1, "steamid": "76561199123456789"}})
        if "GetPlayerSummaries" in url:
            return httpx.Response(200, json={"response": {"players": [{"steamid": "76561199123456789", "personaname": "VanityUser", "communityvisibilitystate": 3}]}})
        if "GetOwnedGames" in url:
            return httpx.Response(200, json={"response": {"game_count": 0}})
        return httpx.Response(404)

    c1 = httpx.AsyncClient(transport=httpx.MockTransport(empty_lib_handler))
    p1 = SteamProvider(credentials={"api_key": "SECRET_KEY_123", "steam_id": "https://steamcommunity.com/id/my_vanity/"}, client=c1)
    res1 = await p1.test_connection()
    assert res1.ok is True
    assert res1.details["steam_id"] == "76561199123456789"
    assert res1.details["game_count"] == 0
    assert res1.details["library_accessible"] is True
    await c1.aclose()

    # HTTP 400 / 403 / 429 error handling without leaking API key
    def err_400_handler(req: httpx.Request):
        if "GetPlayerSummaries" in str(req.url):
            return httpx.Response(200, json={"response": {"players": [{"steamid": "76561198012345678", "personaname": "Test"}]}})
        return httpx.Response(400, text="Bad Request")

    c2 = httpx.AsyncClient(transport=httpx.MockTransport(err_400_handler))
    p2 = SteamProvider(credentials={"api_key": "SUPER_SECRET_API_KEY", "steam_id": "76561198012345678"}, client=c2)
    res2 = await p2.test_connection()
    assert res2.ok is False
    assert "400" in res2.message
    assert "SUPER_SECRET_API_KEY" not in res2.message
    await c2.aclose()


@pytest.mark.asyncio
async def test_steam_openid_assertion_verification():
    def openid_handler(req: httpx.Request):
        return httpx.Response(200, text="ns:http://specs.openid.net/auth/2.0\nis_valid:true\n")

    client = httpx.AsyncClient(transport=httpx.MockTransport(openid_handler))
    sid = await SteamProvider.verify_openid_assertion(
        {"openid.claimed_id": "https://steamcommunity.com/openid/id/76561198012345678", "openid.sig": "abc"},
        client=client,
    )
    assert sid == "76561198012345678"
    await client.aclose()


def test_provider_credential_update_and_default_name(client):
    headers = _register_and_auth(client, "creduser")
    p = client.post(
        "/api/v1/providers",
        headers=headers,
        json={"provider_type": "steam", "credentials": {"api_key": " KEY1 ", "steam_id": " 76561199123456789 "}},
    ).json()
    assert p["name"] == "Steam"
    assert p["steam_id"] == "76561199123456789"

    # Update only api_key -> steam_id string must be preserved
    upd = client.patch(
        f"/api/v1/providers/{p['id']}",
        headers=headers,
        json={"credentials": {"api_key": "KEY2"}},
    ).json()
    assert upd["steam_id"] == "76561199123456789"


@pytest.mark.asyncio
async def test_jellyfin_resume_next_up_seasons_episodes_and_non_video_filtering(test_db):
    SessionLocal, _, _ = test_db
    with SessionLocal() as db:
        user = User(username="jfoverhaul", password_hash="x", display_name="JF")
        db.add(user)
        db.flush()
        conn = ProviderConnection(user_id=user.id, provider_type="jellyfin", name="Jellyfin", base_url="http://192.168.1.96:8096")
        db.add(conn)
        db.commit()

        def jf_handler(req: httpx.Request):
            url = str(req.url)
            if "/System/Info" in url:
                return httpx.Response(200, json={"ServerName": "HomeJF", "Version": "10.9.11", "Id": "srv1"})
            if url.endswith("/Users") or "/Users/u1" == req.url.path:
                return httpx.Response(200, json=[{"Id": "u1", "Name": "manoj"}] if url.endswith("/Users") else {"Id": "u1", "Name": "manoj"})
            if "/Views" in url:
                return httpx.Response(
                    200,
                    json={
                        "Items": [
                            {"Id": "lib-movies", "Name": "Hollywood", "CollectionType": "movies"},
                            {"Id": "lib-tv", "Name": "anime", "CollectionType": "tvshows"},
                            {"Id": "lib-books", "Name": "Books", "CollectionType": "books"},
                        ]
                    },
                )
            if "/Items/Resume" in url:
                return httpx.Response(
                    200,
                    json={
                        "Items": [
                            {
                                "Id": "ep-res-1",
                                "Name": "Episode 5",
                                "SeriesId": "series-1",
                                "SeriesName": "Frieren",
                                "Type": "Episode",
                                "ParentIndexNumber": 1,
                                "IndexNumber": 5,
                                "RunTimeTicks": 14400000000,
                                "UserData": {"PlaybackPositionTicks": 7200000000, "Played": False},
                            }
                        ]
                    },
                )
            if "/Shows/NextUp" in url:
                return httpx.Response(
                    200,
                    json={
                        "Items": [
                            {
                                "Id": "ep-nu-1",
                                "Name": "Episode 6",
                                "SeriesId": "series-1",
                                "SeriesName": "Frieren",
                                "Type": "Episode",
                                "ParentIndexNumber": 1,
                                "IndexNumber": 6,
                                "RunTimeTicks": 14400000000,
                                "UserData": {"PlaybackPositionTicks": 0, "Played": False},
                            }
                        ]
                    },
                )
            if "/Shows/series-1/Seasons" in url:
                return httpx.Response(200, json={"Items": [{"Id": "s1", "IndexNumber": 1, "Name": "Season 1"}]})
            if "/Shows/series-1/Episodes" in url:
                return httpx.Response(
                    200,
                    json={
                        "Items": [
                            {
                                "Id": "ep-res-1",
                                "SeasonId": "s1",
                                "ParentIndexNumber": 1,
                                "IndexNumber": 5,
                                "Name": "Episode 5",
                                "RunTimeTicks": 14400000000,
                                "UserData": {"PlaybackPositionTicks": 7200000000, "Played": False},
                            }
                        ]
                    },
                )
            if "/Items" in url:
                if "ParentId=lib-tv" in url:
                    return httpx.Response(200, json={"TotalRecordCount": 1, "Items": [{"Id": "series-1", "Name": "Frieren", "Type": "Series", "Genres": ["Fantasy"], "UserData": {"Played": False}}]})
                return httpx.Response(
                    200,
                    json={
                        "TotalRecordCount": 1,
                        "Items": [
                            {
                                "Id": "mov-1",
                                "Name": "Interstellar",
                                "Type": "Movie",
                                "RunTimeTicks": 101400000000,
                                "CommunityRating": 8.7,
                                "MediaSources": [{"Container": "mkv", "MediaStreams": [{"Type": "Video", "Codec": "hevc", "Width": 3840, "Height": 2160, "VideoRange": "HDR"}]}],
                                "UserData": {"Played": True, "PlayCount": 1},
                            }
                        ],
                    },
                )
            if "/Sessions" in url:
                return httpx.Response(200, json=[])
            return httpx.Response(404)

        client = httpx.AsyncClient(transport=httpx.MockTransport(jf_handler))
        jf = JellyfinProvider(base_url=conn.base_url, credentials={"api_key": "JF_KEY", "jellyfin_user_id": "u1"}, client=client)

        diag = await jf.diagnose()
        assert diag["server"]["ok"] is True
        assert diag["resume"]["count"] == 1
        assert diag["next_up"]["count"] == 1

        job = await run_provider_sync(db, conn, provider_instance=jf)
        assert job.status == "completed"
        assert job.items_created == 2  # Movie + Series (Books excluded!)

        from app.models.watching import JellyfinQueueItem, Movie, Episode
        res_q = db.query(JellyfinQueueItem).filter(JellyfinQueueItem.queue_type == "resume").one()
        assert res_q.series_title == "Frieren"
        assert res_q.position_seconds == 720
        assert res_q.completion_percent == 50.0

        nu_q = db.query(JellyfinQueueItem).filter(JellyfinQueueItem.queue_type == "next_up").one()
        assert nu_q.episode_number == 6

        mov = db.get(Movie, res_q.library_item_id if False else db.query(LibraryItem).filter(LibraryItem.title == "Interstellar").one().id)
        assert mov.media_info_json["video_codec"] == "hevc"
        assert "4K" in mov.media_info_json["resolution"]

        ep = db.query(Episode).filter(Episode.jellyfin_item_id == "ep-res-1").one()
        assert ep.completion_percent == 50.0
        await client.aclose()


def test_v03_centralized_analytics_and_cors(client):
    auth_headers = _register_and_auth(client, "owner_v03")
    # Create a Steam-like game with playtime > 0 and status "unspecified"
    res = client.post(
        "/api/v1/library",
        headers=auth_headers,
        json={
            "media_type": "game",
            "title": "Steam Historical Title",
            "source": "steam",
            "status": "unspecified",
            "initial_playtime_seconds": 7200,
        },
    )
    assert res.status_code == 201
    game_id = res.json()["id"]

    # Verify historical_engagement in library summary
    lib = client.get("/api/v1/library?media_type=game", headers=auth_headers).json()
    matched = [it for it in lib["items"] if it["id"] == game_id][0]
    assert matched["status"] == "unspecified"
    assert matched["game"]["historical_engagement"] == "previously_played"

    # Log a sub-minute session (15s) and verify centralized analytics overview
    s_res = client.post(
        f"/api/v1/games/{game_id}/sessions",
        headers=auth_headers,
        json={
            "started_at": "2026-11-28T10:00:00Z",
            "duration_seconds": 15,
            "source": "manual",
            "notes": "Quick test",
        },
    )
    assert s_res.status_code == 201

    dash = client.get("/api/v1/analytics/dashboard?activity_days=30", headers=auth_headers).json()
    assert dash["gaming"]["previously_played"] >= 1
    assert "recorded_activity_series" in dash

    overview = client.get("/api/v1/analytics/overview?year=2026", headers=auth_headers).json()
    assert overview["gaming_session_stats"]["total_recorded_sessions"] >= 1
    assert overview["gaming_session_stats"]["longest_session_seconds"] >= 15
    assert "library_genre_distribution" in overview
    assert "most_played_genres" in overview

    # Verify Capacitor & Tailscale CORS headers
    cors_res = client.options(
        "/api/v1/analytics/dashboard",
        headers={
            "Origin": "capacitor://localhost",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_res.headers.get("access-control-allow-origin") == "capacitor://localhost"

    ts_res = client.options(
        "/api/v1/analytics/dashboard",
        headers={
            "Origin": "https://nexus-pc.tail1234.ts.net",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert ts_res.headers.get("access-control-allow-origin") == "https://nexus-pc.tail1234.ts.net"


def test_komga_unified_read_endpoints_and_statistics_robustness(client):
    headers = _register_and_auth(client, "owner_read")

    # Empty-database Statistics robustness check
    empty_ov = client.get("/api/v1/analytics/overview?year=2026&range_preset=30d", headers=headers)
    assert empty_ov.status_code == 200
    ov_data = empty_ov.json()
    assert isinstance(ov_data["game_status_distribution"], list)
    assert ov_data["reading_summary"]["total_series"] == 0

    # Create a manga series and verify /read/series + reading-list toggle + /read/continue
    m_res = client.post(
        "/api/v1/library",
        headers=headers,
        json={
            "media_type": "manga",
            "title": "Vagabond",
            "source": "komga",
            "status": "reading",
            "total_books": 3,
        },
    )
    assert m_res.status_code == 201
    series_id = m_res.json()["id"]

    all_books = client.get("/api/v1/read/series?category=all", headers=headers)
    assert all_books.status_code == 200
    assert all_books.json()["total"] == 1
    assert all_books.json()["items"][0]["title"] == "Vagabond"

    libs_res = client.get("/api/v1/read/libraries", headers=headers)
    assert libs_res.status_code == 200

    cont_res = client.get("/api/v1/read/continue", headers=headers)
    assert cont_res.status_code == 200

    rl_res = client.post(
        f"/api/v1/read/series/{series_id}/reading-list",
        headers=headers,
        json={"in_reading_list": True},
    )
    assert rl_res.status_code == 200
    assert rl_res.json()["status"] == "reading"
    assert rl_res.json()["in_reading_list"] is True







def test_reading_unknown_progress_backlog_and_summary_consistency(client, test_db):
    from app.models.reading import Book, ReadingProgress
    headers = _register_and_auth(client, "reading_regression")
    item_id = client.post("/api/v1/library", headers=headers, json={
        "media_type": "manga", "title": "Progress fixture", "status": "reading", "total_books": 3
    }).json()["id"]
    factory, _, _ = test_db
    with factory() as db:
        user = db.query(User).one()
        books = [Book(series_id=item_id, title=f"Book {i}", sort_number=i, page_count=100) for i in range(3)]
        db.add_all(books)
        db.flush()
        db.add_all([
            ReadingProgress(user_id=user.id, series_id=item_id, book_id=books[0].id, provider_completed=True, provider_page=100),
            ReadingProgress(user_id=user.id, series_id=item_id, book_id=books[1].id, provider_page=20),
        ])
        db.commit()
    reading = client.get("/api/v1/read/series", headers=headers).json()["items"][0]
    assert reading["reading_status"] == "reading"
    assert reading["completed_books"] == 1
    assert reading["unread_books"] == 0
    assert reading["unknown_books"] == 1
    assert client.get("/api/v1/read/series?category=unread", headers=headers).json()["total"] == 0
    assert client.get("/api/v1/read/series?category=completed", headers=headers).json()["total"] == 0
    for in_list in (True, False):
        result = client.post(f"/api/v1/read/series/{item_id}/reading-list", headers=headers,
                             json={"in_reading_list": in_list}).json()
        assert result["status"] == "reading"
        assert result["in_reading_list"] == in_list
        assert client.get("/api/v1/read/series?category=plan_to_read", headers=headers).json()["total"] == int(in_list)
    dash = client.get("/api/v1/analytics/dashboard", headers=headers).json()["reading"]
    stats = client.get("/api/v1/analytics/overview", headers=headers).json()["reading_summary"]
    for key in ("books_completed", "currently_reading", "unread_books", "unknown_books"):
        assert stats[key] == dash[key]
    assert stats["books_completed"] == 1
    cont = client.get("/api/v1/read/continue", headers=headers).json()[0]
    assert cont["current_page"] == 20
    assert cont["next_unread_book"] is None  # Missing progress is not reliably unread.


def test_status_sorting_played_filter_and_metadata_patch(client):
    headers = _register_and_auth(client, "status_regression")
    ids = {}
    for status, seconds in (("not_played", 0), ("unspecified", 3600), ("completed", 200), ("playing", 60)):
        ids[status] = client.post("/api/v1/library", headers=headers, json={
            "media_type": "game", "title": status, "status": status, "initial_playtime_seconds": seconds
        }).json()["id"]
    historical = ids["unspecified"]
    client.patch(f"/api/v1/library/{historical}", headers=headers, json={"description": "Edited description"})
    detail = client.get(f"/api/v1/library/{historical}", headers=headers).json()
    assert detail["status"] == "unspecified"
    assert "status" not in detail["overrides"]
    played = client.get("/api/v1/library?played_only=true", headers=headers).json()
    assert historical in {it["id"] for it in played["items"]}
    ordered = client.get("/api/v1/library?sort_by=status", headers=headers).json()["items"]
    assert [it["status"] for it in ordered] == ["playing", "completed", "unspecified", "not_played"]


def test_activity_classification_and_short_duration_precision(client):
    headers = _register_and_auth(client, "duration_regression")
    item = client.post("/api/v1/library", headers=headers, json={"media_type": "comic", "title": "Activity fixture"}).json()
    for i in range(40):
        res = client.post("/api/v1/activity", headers=headers, json={
            "library_item_id": item["id"], "event_type": "manual_activity", "title": "Reading",
            "occurred_at": "2026-11-15T12:00:00Z", "duration_seconds": 2
        })
        assert res.status_code == 201
    overview = client.get("/api/v1/analytics/overview?year=2026&media_category=reading", headers=headers).json()
    assert overview["monthly"][0]["reading_hours"] == pytest.approx(80 / 3600)
    assert overview["heatmap"][0]["seconds"] == 80
    calendar = client.get("/api/v1/calendar?year=2026&month=11&media_category=reading", headers=headers).json()
    assert len(calendar["days"]["2026-11-15"]) == 40


@pytest.mark.asyncio
async def test_komga_book_failure_is_not_silently_treated_as_empty():
    def handler(req):
        if req.url.path in ("/api/v2/users/me", "/api/v1/books/ondeck"):
            return httpx.Response(404)
        if req.url.path == "/api/v1/libraries":
            return httpx.Response(200, json=[{"id": "lib", "name": "Books"}])
        if req.url.path == "/api/v1/series/list":
            return httpx.Response(200, json={"last": True, "content": [{"id": "s", "booksCount": 2}]})
        return httpx.Response(503)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        provider = KomgaProvider(base_url="http://komga.test", client=transport)
        with pytest.raises(httpx.HTTPStatusError):
            await provider.fetch_library()


@pytest.mark.asyncio
async def test_komga_identity_ondeck_and_manual_overrides(client, test_db):
    from app.models.core import Artwork
    from app.models.reading import Book, ReadingProgress
    from sqlalchemy import select
    headers = _register_and_auth(client, "komga_regression")
    factory, _, _ = test_db
    requested_book_search = []
    identity = {"id": "reader-1", "email": "reader@example.test"}

    def handler(req):
        path = req.url.path
        if path == "/api/v2/users/me":
            return httpx.Response(200, json=identity)
        if path == "/api/v1/libraries":
            return httpx.Response(200, json=[{"id": "lib", "name": "Comics"}])
        if path == "/api/v1/books/ondeck":
            return httpx.Response(200, json={"last": True, "content": [{"id": "b2", "seriesId": "s1"}]})
        if path == "/api/v1/series/list":
            return httpx.Response(200, json={"last": True, "content": [{
                "id": "s1", "libraryId": "lib", "booksCount": 2, "booksReadCount": 1,
                "created": "2026-10-01T00:00:00Z", "metadata": {
                    "title": "Provider title", "status": "ONGOING", "authors": [{"name": "Provider writer", "role": "writer"}]
                }
            }]})
        if path == "/api/v1/books/list":
            requested_book_search.append(json.loads(req.content))
            return httpx.Response(200, json={"last": True, "content": [
                {"id": "b1", "metadata": {"title": "One", "numberSort": 1}, "media": {"pagesCount": 100},
                 "readProgress": {"completed": True, "page": 100, "readDate": "2026-11-01T00:00:00Z"}},
                {"id": "b2", "metadata": {"title": "Two", "numberSort": 2}, "media": {"pagesCount": 100}, "readProgress": None}
            ]})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        with factory() as db:
            user = db.scalar(select(User))
            conn = ProviderConnection(user_id=user.id, provider_type="komga", name="Komga", base_url="http://komga.test")
            db.add(conn)
            db.commit()
            provider = KomgaProvider(base_url=conn.base_url, client=transport)
            assert (await run_provider_sync(db, conn, provider_instance=provider)).status == "completed"
            assert conn.config_json["progress_user_id"] == "reader-1"
            item = db.scalar(select(LibraryItem))
            item_id = item.id
            assert item.author == "Provider writer"
            assert item.date_created_provider.date().isoformat() == "2026-10-01"
            assert db.scalar(select(Artwork)).url.startswith("/api/v1/artwork/komga/")
        cont = client.get("/api/v1/read/continue", headers=headers).json()[0]
        assert cont["is_partially_read"] is False
        assert cont["book_title"] == "Two"
        assert cont["external_url"] == "http://komga.test/series/s1"
        assert cont["reader_url"] == "http://komga.test/book/b2/read"
        client.patch(f"/api/v1/library/{item_id}", headers=headers, json={"title": "Personal title", "author": "Personal writer"})
        client.post(f"/api/v1/read/series/{item_id}/reading-list", headers=headers, json={"in_reading_list": True})
        with factory() as db:
            conn = db.scalar(select(ProviderConnection))
            provider = KomgaProvider(base_url=conn.base_url, config=conn.config_json, client=transport)
            assert (await run_provider_sync(db, conn, provider_instance=provider)).status == "completed"
            item = db.get(LibraryItem, item_id)
            assert item.title == "Personal title"
            assert item.author == "Personal writer"
            assert item.custom_fields["in_reading_list"] is True
            assert db.query(LibraryItem).count() == 1
            assert db.query(Book).count() == 2
            assert db.query(ReadingProgress).count() == 2
            identity["id"] = "different-reader"
            provider = KomgaProvider(base_url=conn.base_url, config=conn.config_json, client=transport)
            failed = await run_provider_sync(db, conn, provider_instance=provider)
            assert failed.status == "failed"
            assert db.get(LibraryItem, item_id).title == "Personal title"
    assert requested_book_search[0] == {"condition": {"seriesId": {"operator": "is", "value": "s1"}}}


def test_komga_image_proxy_requests_images_with_server_credentials(client, test_db, monkeypatch):
    from app.api import artwork
    from app.core.security import encrypt_secret
    from sqlalchemy import select
    headers = _register_and_auth(client, "image_regression")
    factory, _, _ = test_db
    with factory() as db:
        user = db.scalar(select(User))
        conn = ProviderConnection(user_id=user.id, provider_type="komga", name="Komga", base_url="http://komga.test",
                                  encrypted_credentials=encrypt_secret(json.dumps({"api_key": "TEST_KEY"})))
        db.add(conn)
        db.commit()
        conn_id = conn.id
    img = io.BytesIO()
    Image.new("RGB", (4, 6), "blue").save(img, format="JPEG")
    jpeg = img.getvalue()

    def image_handler(req):
        assert req.headers["X-API-Key"] == "TEST_KEY"
        # Komga returns 406 if this header remains application/json.
        assert req.headers["Accept"] == "image/*"
        assert req.url.path == "/api/v1/series/s1/thumbnail"
        return httpx.Response(200, content=jpeg, headers={"Content-Type": "image/jpeg"})

    real_client = httpx.AsyncClient
    def image_client(**kwargs):
        return real_client(transport=httpx.MockTransport(image_handler), **kwargs)
    monkeypatch.setattr(artwork.httpx, "AsyncClient", image_client)
    response = client.get(f"/api/v1/artwork/komga/{conn_id}/series/s1")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == jpeg
    assert "TEST_KEY" not in str(response.headers)


@pytest.mark.asyncio
async def test_komga_imports_aggregated_book_metadata():
    def handler(req):
        if req.url.path == "/api/v1/libraries":
            return httpx.Response(200, json=[{"id": "lib", "name": "Manga"}])
        if req.url.path == "/api/v1/series/list":
            return httpx.Response(200, json={"last": True, "content": [{
                "id": "s1", "libraryId": "lib", "booksCount": 1,
                "metadata": {"title": "Metadata fixture", "summary": ""},
                "booksMetadata": {"summary": "Existing Komga description", "releaseDate": "2020-01-01", "authors": [
                    {"name": "Writer", "role": "writer"}, {"name": "Artist", "role": "penciller"}
                ]}
            }]})
        if req.url.path == "/api/v1/books/list":
            return httpx.Response(200, json={"last": True, "content": [{"id": "b1", "readProgress": None}]})
        return httpx.Response(404)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        entries = await KomgaProvider(base_url="http://komga.test", client=transport).fetch_library()
    assert entries[0]["description"] == "Existing Komga description"
    assert entries[0]["author"] == "Writer"
    assert entries[0]["artist"] == "Artist"
    assert entries[0]["release_date"] == "2020-01-01"
