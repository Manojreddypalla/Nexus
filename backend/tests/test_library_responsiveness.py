"""Regression checks for shared favorites and bounded library-card queries."""
from sqlalchemy import event

from test_nexus import client, test_db, _register_and_auth
from app.models.core import Artwork, LibraryItem, Rating, User
from app.models.gaming import Game, GamingSession
from app.models.provider_gaming import GameProviderOwnership
from datetime import datetime, timezone
import asyncio
import pytest
from app.services.image_cache_service import ImageCache


def test_large_library_uses_batched_queries_and_preserves_card_data(client, test_db):
    headers = _register_and_auth(client)
    factory, engine, _ = test_db
    with factory() as db:
        user = db.query(User).one()
        for index in range(300):
            item_id = f"card-{index}"
            db.add(LibraryItem(id=item_id, user_id=user.id, title=f"Game {index:03}", media_type="game", source="steam", status="playing"))
            db.add(Game(library_item_id=item_id, effective_playtime_seconds=index * 60))
        db.add(Artwork(library_item_id="card-299", kind="cover", source="local_upload", url="/custom-cover.png", is_primary=True))
        db.add(Rating(library_item_id="card-299", user_id=user.id, score=9.5))
        db.add(GameProviderOwnership(game_id="card-299", provider_type="epic", external_id="test-app", playtime_seconds=123))
        db.add(GamingSession(game_id="card-299", user_id=user.id, started_at=datetime.now(timezone.utc), is_active=True, source="timer"))
        db.commit()
    statements = []
    def track(_conn, _cursor, statement, _params, _context, _many):
        statements.append(statement)
    event.listen(engine, "before_cursor_execute", track)
    try:
        response = client.get("/api/v1/library?media_type=game&sort_by=playtime&sort_dir=desc&limit=20", headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 300
    assert len(data["items"]) == 20
    assert len(statements) < 20, f"Library executed {len(statements)} SQL statements"
    first = data["items"][0]
    assert first["id"] == "card-299"
    assert first["cover_url"] == "/custom-cover.png"
    assert first["rating"] == 9.5
    assert first["game"]["is_running"] is True
    assert first["game"]["provider_playtime"][0]["seconds"] == 123


def test_category_favorites_share_saved_state_and_exclude_other_categories(client):
    headers = _register_and_auth(client)
    ids = {}
    for media_type in ("game", "movie", "tv_show", "anime", "manga", "comic"):
        response = client.post("/api/v1/library", headers=headers, json={"media_type": media_type, "title": f"Favorite {media_type}", "is_favorite": True})
        assert response.status_code == 201
        ids[media_type] = response.json()["id"]
    client.post("/api/v1/library", headers=headers, json={"media_type": "game", "title": "Not a favorite"})
    games = client.get("/api/v1/library?media_type=game&favorite=true", headers=headers).json()
    assert {item["id"] for item in games["items"]} == {ids["game"]}
    watch = client.get("/api/v1/watch/all-media?favorite=true", headers=headers).json()
    assert {item["media_type"] for item in watch["items"]} == {"movie", "tv_show", "anime"}
    books = client.get("/api/v1/read/series?favorite=true", headers=headers).json()
    assert {item["media_type"] for item in books["items"]} == {"manga", "comic"}
    assert client.get("/api/v1/library?favorite=true", headers=headers).json()["total"] == 6
    assert client.patch(f"/api/v1/library/{ids['game']}", headers=headers, json={"is_favorite": False}).status_code == 200
    assert client.get("/api/v1/library?media_type=game&favorite=true", headers=headers).json()["total"] == 0
    assert client.get("/api/v1/library?favorite=true", headers=headers).json()["total"] == 5


def test_library_preferences_patch_persists_and_merges_independent_changes(client):
    headers = _register_and_auth(client)
    endpoint = "/api/v1/system/library-preferences/gaming"
    assert client.patch(endpoint, headers=headers, json={"sort_by": "playtime", "sort_dir": "desc"}).status_code == 200
    assert client.patch(endpoint, headers=headers, json={"card_size": "small", "view_mode": "list"}).status_code == 200
    saved = client.get("/api/v1/system/preferences", headers=headers).json()["library_settings"]["gaming"]
    assert saved == {"sort_by": "playtime", "sort_dir": "desc", "card_size": "small", "view_mode": "list"}
    assert client.patch(endpoint, headers=headers, json={"card_size": "invalid"}).status_code == 422
    assert client.patch("/api/v1/system/library-preferences/unknown", headers=headers, json={"sort_by": "title"}).status_code == 422


def test_custom_game_order_survives_filtering_other_sorts_and_new_imports(client):
    headers = _register_and_auth(client)
    ids = {}
    for title in ("Alpha", "Beta", "Gamma"):
        ids[title] = client.post("/api/v1/library", headers=headers, json={"media_type": "game", "title": title, "is_favorite": title != "Beta"}).json()["id"]
    endpoint = "/api/v1/library/order"
    assert client.post(endpoint, headers=headers, json={"item_id": ids["Gamma"], "placement": "top"}).status_code == 200
    def titles(query):
        return [item["title"] for item in client.get(f"/api/v1/library?media_type=game&{query}", headers=headers).json()["items"]]
    assert titles("sort_by=custom") == ["Gamma", "Alpha", "Beta"]
    assert titles("sort_by=custom&favorite=true") == ["Gamma", "Alpha"]
    assert titles("sort_by=title") == ["Alpha", "Beta", "Gamma"]
    client.post("/api/v1/library", headers=headers, json={"media_type": "game", "title": "A new import"})
    assert titles("sort_by=custom") == ["Gamma", "Alpha", "Beta", "A new import"]
    client.post(endpoint, headers=headers, json={"item_id": ids["Gamma"], "placement": "after", "target_id": ids["Beta"]})
    assert titles("sort_by=custom") == ["Alpha", "Beta", "Gamma", "A new import"]
    client.post(endpoint, headers=headers, json={"item_id": ids["Gamma"], "placement": "up"})
    assert titles("sort_by=custom") == ["Alpha", "Gamma", "Beta", "A new import"]
    client.post(endpoint, headers=headers, json={"item_id": ids["Gamma"], "placement": "down"})
    assert titles("sort_by=custom") == ["Alpha", "Beta", "Gamma", "A new import"]
    assert client.post(endpoint, headers=headers, json={"item_id": ids["Gamma"], "placement": "before", "target_id": "another-users-game"}).status_code == 400
    assert titles("sort_by=custom") == ["Alpha", "Beta", "Gamma", "A new import"]


@pytest.mark.asyncio
async def test_image_cache_coalesces_requests_and_bounds_memory():
    cache = ImageCache(max_bytes=6)
    calls = 0
    async def fetch():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return b"1234", "image/jpeg"
    results = await asyncio.gather(*(cache.get_or_fetch("same-image", fetch) for _ in range(8)))
    assert calls == 1
    assert all(result == (b"1234", "image/jpeg") for result in results)
    await cache.get_or_fetch("second-image", fetch)
    assert cache.size_bytes <= 6
    assert "same-image" not in cache.entries
    assert not cache.locks


@pytest.mark.asyncio
async def test_image_cache_expires_and_does_not_store_failures():
    now = [100]
    cache = ImageCache(ttl_seconds=10, clock=lambda: now[0])
    calls = 0
    async def fetch():
        nonlocal calls
        calls += 1
        return b"art", "image/png"
    await cache.get_or_fetch("cover", fetch)
    now[0] += 11
    await cache.get_or_fetch("cover", fetch)
    assert calls == 2
    async def missing():
        return None
    assert await cache.get_or_fetch("missing", missing) is None
    assert "missing" not in cache.entries
