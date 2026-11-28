from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.core import LibraryItem
from app.models.gaming import Game, GamingSession, PlaytimeAdjustment
from app.models.provider_gaming import GameProviderOwnership
from app.services.activity_service import record_activity


def recalculate_game_playtime(db: Session, game: Game) -> Game:
    """Recalculate manual_sessions_seconds, adjustment_seconds, and effective_playtime_seconds.

    All durations are stored as integer seconds.
    Sessions flagged with overlaps_steam=True are excluded from manual_sessions_seconds
    to prevent double-counting with Steam's imported total.
    """
    sessions_sum = db.scalar(
        select(func.coalesce(func.sum(GamingSession.duration_seconds), 0)).where(
            GamingSession.game_id == game.library_item_id,
            GamingSession.is_active.is_(False),
            GamingSession.overlaps_steam.is_(False),
        )
    ) or 0

    adjustments_sum = db.scalar(
        select(func.coalesce(func.sum(PlaytimeAdjustment.delta_seconds), 0)).where(
            PlaytimeAdjustment.game_id == game.library_item_id
        )
    ) or 0

    game.manual_sessions_seconds = int(sessions_sum)
    game.adjustment_seconds = int(adjustments_sum)

    provider_totals = db.scalars(select(GameProviderOwnership.playtime_seconds).where(GameProviderOwnership.game_id == game.library_item_id)).all()
    imported_seconds = max([int(game.steam_playtime_seconds or 0)] + [int(x) for x in provider_totals if x is not None])
    # Multiple provider aggregates may describe overlapping play. Keep each source
    # separately and use the largest as a conservative combined lifetime baseline.
    if game.display_override_seconds is not None:
        game.effective_playtime_seconds = max(0, int(game.display_override_seconds))
    else:
        game.effective_playtime_seconds = max(
            0,
            imported_seconds + game.manual_sessions_seconds + game.adjustment_seconds,
        )

    db.add(game)
    return game


def start_timer_session(db: Session, game: Game, user_id: str, notes: Optional[str] = None) -> GamingSession:
    active = db.scalar(
        select(GamingSession).where(
            GamingSession.game_id == game.library_item_id,
            GamingSession.user_id == user_id,
            GamingSession.is_active.is_(True),
        )
    )
    if active:
        return active

    now = datetime.now(timezone.utc)
    session = GamingSession(
        game_id=game.library_item_id,
        user_id=user_id,
        started_at=now,
        ended_at=None,
        duration_seconds=0,
        source="timer",
        is_active=True,
        notes=notes,
    )
    db.add(session)
    if not game.first_played_at:
        game.first_played_at = now
    game.last_played_at = now

    item = db.get(LibraryItem, game.library_item_id)
    if item:
        if item.status == "not_played":
            item.status = "playing"
        record_activity(
            db=db,
            user_id=user_id,
            library_item_id=item.id,
            event_type="game_session_started",
            title=f"Started playing {item.title}",
            description=notes,
            source_provider="manual",
            provenance="measured",
            occurred_at=now,
        )
    db.flush()
    return session


def stop_timer_session(db: Session, game: Game, session_id: str, user_id: str) -> Optional[GamingSession]:
    session = db.get(GamingSession, session_id)
    if not session or session.game_id != game.library_item_id or session.user_id != user_id:
        return None
    if not session.is_active:
        return session

    now = datetime.now(timezone.utc)
    started = session.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    duration = max(1, int((now - started).total_seconds()))

    session.ended_at = now
    session.duration_seconds = duration
    session.is_active = False
    if game.steam_appid and game.steam_playtime_seconds > 0:
        # Flag potential overlap if this is a Steam-linked game so user can reconcile
        session.overlaps_steam = False
        game.overlap_flagged = True
        game.overlap_note = (
            "Manual timer session recorded on a Steam-linked game. "
            "Verify during next Steam sync to avoid double-counting."
        )

    game.last_played_at = now
    db.flush()
    db.flush()
    recalculate_game_playtime(db, game)

    item = db.get(LibraryItem, game.library_item_id)
    if item:
        record_activity(
            db=db,
            user_id=user_id,
            library_item_id=item.id,
            event_type="game_session_completed",
            title=f"Played {item.title}",
            description=session.notes,
            source_provider="manual",
            provenance="measured",
            occurred_at=now,
            duration_seconds=duration,
        )
    db.flush()
    return session


def add_manual_session(
    db: Session,
    game: Game,
    user_id: str,
    started_at: datetime,
    duration_seconds: int,
    source: str = "manual",
    notes: Optional[str] = None,
    overlaps_steam: bool = False,
) -> GamingSession:
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    ended_at = datetime.fromtimestamp(started_at.timestamp() + duration_seconds, tz=timezone.utc)

    session = GamingSession(
        game_id=game.library_item_id,
        user_id=user_id,
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=max(0, int(duration_seconds)),
        source=source,
        is_active=False,
        overlaps_steam=overlaps_steam,
        notes=notes,
    )
    db.add(session)
    if not game.first_played_at or started_at < (
        game.first_played_at.replace(tzinfo=timezone.utc) if game.first_played_at.tzinfo is None else game.first_played_at
    ):
        game.first_played_at = started_at
    if not game.last_played_at or ended_at > (
        game.last_played_at.replace(tzinfo=timezone.utc) if game.last_played_at.tzinfo is None else game.last_played_at
    ):
        game.last_played_at = ended_at

    db.flush()
    recalculate_game_playtime(db, game)

    item = db.get(LibraryItem, game.library_item_id)
    if item:
        record_activity(
            db=db,
            user_id=user_id,
            library_item_id=item.id,
            event_type="game_session_completed",
            title=f"Played {item.title}",
            description=notes,
            source_provider=source,
            provenance="manual" if source == "manual" else "measured",
            occurred_at=ended_at,
            duration_seconds=duration_seconds,
        )
    db.flush()
    return session


def add_playtime_adjustment(
    db: Session,
    game: Game,
    user_id: str,
    delta_seconds: int,
    reason: str = "Historical playtime adjustment",
) -> PlaytimeAdjustment:
    adj = PlaytimeAdjustment(
        game_id=game.library_item_id,
        user_id=user_id,
        delta_seconds=int(delta_seconds),
        reason=reason,
    )
    db.add(adj)
    db.flush()
    recalculate_game_playtime(db, game)
    return adj


def set_playtime_override(db: Session, game: Game, override_seconds: Optional[int]) -> Game:
    game.display_override_seconds = max(0, int(override_seconds)) if override_seconds is not None else None
    return recalculate_game_playtime(db, game)
