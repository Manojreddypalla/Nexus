from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.core import LibraryItem, User
from app.models.gaming import Game, GameInstallation, GamingSession
from app.services.playtime_service import (
    add_manual_session,
    add_playtime_adjustment,
    recalculate_game_playtime,
    set_playtime_override,
    start_timer_session,
    stop_timer_session,
)

router = APIRouter(prefix="/games", tags=["gaming"])


class StartTimerRequest(BaseModel):
    notes: Optional[str] = None


class ManualSessionRequest(BaseModel):
    started_at: datetime
    duration_seconds: int = Field(ge=0)
    source: str = "manual"
    notes: Optional[str] = None
    overlaps_steam: bool = False


class UpdateSessionRequest(BaseModel):
    duration_seconds: Optional[int] = Field(default=None, ge=0)
    notes: Optional[str] = None
    overlaps_steam: Optional[bool] = None


class PlaytimeAdjustmentRequest(BaseModel):
    delta_seconds: int
    reason: str = "Historical playtime adjustment"


class PlaytimeOverrideRequest(BaseModel):
    override_seconds: Optional[int] = Field(default=None, ge=0)


class InstallationRequest(BaseModel):
    label: str = "Primary PC"
    install_path: Optional[str] = None
    executable_path: Optional[str] = None
    launch_args: Optional[str] = None
    platform: str = "Windows"
    storage_location: str = "Local Drive"


def _get_user_game(db: Session, item_id: str, user_id: str) -> Game:
    item = db.get(LibraryItem, item_id)
    if not item or item.user_id != user_id or item.media_type != "game":
        raise HTTPException(status_code=404, detail="Game not found")
    game = db.get(Game, item_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game record not found")
    return game


@router.post("/{item_id}/sessions/start")
def start_session(
    item_id: str,
    payload: StartTimerRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    session = start_timer_session(db, game, user.id, payload.notes)
    db.commit()
    return {
        "id": session.id,
        "started_at": session.started_at.isoformat(),
        "is_active": session.is_active,
    }


@router.post("/{item_id}/sessions/{session_id}/stop")
def stop_session(
    item_id: str,
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    session = stop_timer_session(db, game, session_id, user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    db.commit()
    return {
        "id": session.id,
        "duration_seconds": session.duration_seconds,
        "effective_playtime_seconds": game.effective_playtime_seconds,
        "overlap_flagged": game.overlap_flagged,
    }


@router.post("/{item_id}/sessions", status_code=status.HTTP_201_CREATED)
def create_manual_session(
    item_id: str,
    payload: ManualSessionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    session = add_manual_session(
        db=db,
        game=game,
        user_id=user.id,
        started_at=payload.started_at,
        duration_seconds=payload.duration_seconds,
        source=payload.source,
        notes=payload.notes,
        overlaps_steam=payload.overlaps_steam,
    )
    db.commit()
    return {
        "id": session.id,
        "duration_seconds": session.duration_seconds,
        "effective_playtime_seconds": game.effective_playtime_seconds,
    }


@router.patch("/{item_id}/sessions/{session_id}")
def update_session(
    item_id: str,
    session_id: str,
    payload: UpdateSessionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    session = db.get(GamingSession, session_id)
    if not session or session.game_id != game.library_item_id or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    if payload.duration_seconds is not None:
        session.duration_seconds = payload.duration_seconds
    if payload.notes is not None:
        session.notes = payload.notes
    if payload.overlaps_steam is not None:
        session.overlaps_steam = payload.overlaps_steam
    db.flush()
    recalculate_game_playtime(db, game)
    db.commit()
    return {"id": session.id, "effective_playtime_seconds": game.effective_playtime_seconds}


@router.delete("/{item_id}/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    item_id: str,
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    session = db.get(GamingSession, session_id)
    if not session or session.game_id != game.library_item_id or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(session)
    db.flush()
    recalculate_game_playtime(db, game)
    db.commit()


@router.post("/{item_id}/adjustments", status_code=status.HTTP_201_CREATED)
def create_adjustment(
    item_id: str,
    payload: PlaytimeAdjustmentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    adj = add_playtime_adjustment(db, game, user.id, payload.delta_seconds, payload.reason)
    db.commit()
    return {
        "id": adj.id,
        "delta_seconds": adj.delta_seconds,
        "effective_playtime_seconds": game.effective_playtime_seconds,
        "steam_playtime_seconds": game.steam_playtime_seconds,
        "adjustment_seconds": game.adjustment_seconds,
    }


@router.put("/{item_id}/playtime-override")
def override_playtime(
    item_id: str,
    payload: PlaytimeOverrideRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    set_playtime_override(db, game, payload.override_seconds)
    db.commit()
    return {
        "display_override_seconds": game.display_override_seconds,
        "effective_playtime_seconds": game.effective_playtime_seconds,
    }


@router.post("/{item_id}/installations", status_code=status.HTTP_201_CREATED)
def add_installation(
    item_id: str,
    payload: InstallationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    inst = GameInstallation(
        game_id=game.library_item_id,
        label=payload.label,
        install_path=payload.install_path,
        executable_path=payload.executable_path,
        launch_args=payload.launch_args,
        platform=payload.platform,
        storage_location=payload.storage_location,
    )
    db.add(inst)
    game.is_installed = True
    db.commit()
    return {"id": inst.id, "label": inst.label}


@router.delete("/{item_id}/installations/{inst_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_installation(
    item_id: str,
    inst_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    game = _get_user_game(db, item_id, user.id)
    inst = db.get(GameInstallation, inst_id)
    if not inst or inst.game_id != game.library_item_id:
        raise HTTPException(status_code=404, detail="Installation not found")
    db.delete(inst)
    db.commit()
