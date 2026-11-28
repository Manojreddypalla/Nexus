"""Provider ownership persistence, separate from personal library fields."""
from datetime import datetime, timezone
from sqlalchemy import select

from app.models.core import Artwork, ExternalIdentifier, ImportedMetadata, LibraryItem, MetadataOverride
from app.models.gaming import Achievement, Game
from app.models.provider_gaming import GameProviderOwnership
from app.services.playtime_service import recalculate_game_playtime
from app.services.activity_service import record_activity


def parse_date(value):
    if not value:
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d
    except (TypeError, ValueError):
        return None


def sync_epic_game(db, conn, item, entry):
    game = db.get(Game, item.id)
    if not game:
        game = Game(library_item_id=item.id)
        db.add(game)
        db.flush()
    ownership = db.scalar(select(GameProviderOwnership).where(
        GameProviderOwnership.provider_connection_id == conn.id,
        GameProviderOwnership.external_id == entry["external_id"],
    ))
    if not ownership:
        ownership = GameProviderOwnership(game_id=item.id, provider_connection_id=conn.id,
                                          provider_type="epic", external_id=entry["external_id"])
        db.add(ownership)
    ownership.account_id = (conn.config_json or {}).get("account", {}).get("id")
    if entry.get("playtime_seconds") is not None:
        ownership.playtime_seconds = entry["playtime_seconds"]
    if entry.get("last_played_at"):
        ownership.last_played_at = parse_date(entry["last_played_at"])
    ownership.acquired_at = parse_date(entry.get("acquired_at"))
    previous = ownership.metadata_json or {}
    raw = {**entry.get("raw", {})}
    if not raw.get("achievements") and previous.get("achievements"):
        raw["achievements"] = previous["achievements"]
        raw["achievements_fetched_at"] = previous.get("achievements_fetched_at")
    if not raw.get("catalog") and previous.get("catalog"):
        raw["catalog"] = previous["catalog"]
        raw["catalog_fetched_at"] = previous.get("catalog_fetched_at")
    ownership.metadata_json = raw
    ownership.is_owned = True
    overrides = {x.field_name for x in db.scalars(select(MetadataOverride).where(MetadataOverride.library_item_id == item.id))}
    for field in ("developer", "publisher"):
        if field not in overrides and entry.get(field):
            setattr(item, field, entry[field])
    if ownership.last_played_at and (not game.last_played_at or ownership.last_played_at.timestamp() > game.last_played_at.timestamp()):
        game.last_played_at = ownership.last_played_at
    if entry.get("playtime_seconds") and item.status == "not_played" and "status" not in overrides:
        item.status = "unspecified"
    # Only Epic's real unlock dates can produce achievement activity. Raw provider
    # achievement data is kept independently when a game's schema is unsupported.
    data = (raw.get("achievements") or {}).get("data") or {}
    game_records = (data.get("PlayerAchievement") or {}).get("playerAchievementGameRecordsBySandbox") or {}
    achievements = [x.get("playerAchievement") or {} for record in (game_records.get("records") or []) for x in (record.get("playerAchievements") or [])]
    for achievement in achievements:
        key = achievement.get("achievementName")
        if not key:
            continue
        external = f"epic:{entry['namespace']}:{key}"
        obj = db.scalar(select(Achievement).where(Achievement.game_id == item.id, Achievement.external_id == external))
        if not obj:
            obj = Achievement(game_id=item.id, external_id=external, name=achievement.get("name") or key)
            db.add(obj)
        obj.unlocked_at = parse_date(achievement.get("unlockDate"))
        obj.is_unlocked = bool(achievement.get("unlocked"))
        if obj.is_unlocked and obj.unlocked_at:
            record_activity(db, conn.user_id, "epic_game_achievement_unlocked", f"Unlocked {obj.name} in {item.title}",
                library_item_id=item.id, provider_connection_id=conn.id, source_provider="epic", provenance="imported",
                occurred_at=obj.unlocked_at, dedup_key=f"epic_achievement:{conn.id}:{external}:{obj.unlocked_at.isoformat()}")
    for url in entry.get("screenshots", []):
        if not db.scalar(select(Artwork.id).where(Artwork.library_item_id == item.id, Artwork.url == url)):
            db.add(Artwork(library_item_id=item.id, kind="screenshot", source="provider_url", url=url, is_primary=False))
    db.flush()  # Aggregate queries must see updated ownership.
    recalculate_game_playtime(db, game)
