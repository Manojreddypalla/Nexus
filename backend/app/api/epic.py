import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import parse_qs, urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import SessionLocal, get_db
from app.core.security import decrypt_secret, encrypt_secret
from app.models.core import ProviderConnection, User
from app.models.infrastructure import SynchronizationJob
from app.models.provider_gaming import GameProviderOwnership, ProviderAuthAttempt
from app.providers.epic import EpicError, EpicProvider
from app.services.sync_service import SyncAlreadyRunning, run_provider_sync

router = APIRouter(prefix="/providers/epic", tags=["epic"])


class BeginAuth(BaseModel):
    connection_id: Optional[str] = None


class FinishAuth(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt: str = Field(min_length=32, max_length=128)
    code: str = Field(min_length=1, max_length=4096)


async def sync_in_background(conn_id):
    with SessionLocal() as db:
        conn = db.get(ProviderConnection, conn_id)
        if conn and not conn.is_disconnected and not conn.is_paused:
            try:
                await run_provider_sync(db, conn)
            except SyncAlreadyRunning:
                pass


@router.post("/auth/start")
async def begin_auth(payload: BeginAuth, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.connection_id:
        conn = db.get(ProviderConnection, payload.connection_id)
        if not conn or conn.user_id != user.id or conn.provider_type != "epic":
            raise HTTPException(status_code=404, detail="Epic connection not found")
    now = datetime.now(timezone.utc)
    db.execute(delete(ProviderAuthAttempt).where(ProviderAuthAttempt.expires_at < now))
    state = secrets.token_urlsafe(32)
    db.add(ProviderAuthAttempt(id=hashlib.sha256(state.encode()).hexdigest(), user_id=user.id,
                               connection_id=payload.connection_id, expires_at=now + timedelta(minutes=10)))
    db.commit()
    result = await EpicProvider().worker("login_url")
    return {"attempt": state, "url": result["url"], "expires_in_seconds": 600}


@router.post("/auth/complete")
async def finish_auth(payload: FinishAuth, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = hashlib.sha256(payload.attempt.encode()).hexdigest()
    attempt = db.get(ProviderAuthAttempt, key)
    if not attempt or attempt.user_id != user.id:
        raise HTTPException(status_code=400, detail="Start a new Epic sign-in from Nexus")
    changed = db.execute(update(ProviderAuthAttempt).where(
        ProviderAuthAttempt.id == key, ProviderAuthAttempt.consumed.is_(False),
        ProviderAuthAttempt.expires_at > datetime.now(timezone.utc),
    ).values(consumed=True).execution_options(synchronize_session=False)).rowcount
    db.commit()
    if not changed:
        raise HTTPException(status_code=400, detail="Epic sign-in expired or was already used. Start again.")
    code = payload.code.strip()
    try:
        if code.startswith("{"):
            code = json.loads(code).get("authorizationCode", "")
        elif code.startswith("https://"):
            code = parse_qs(urlparse(code).query).get("code", [""])[0]
        if not code or len(code) > 512:
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Paste the authorization code or JSON returned by Epic")
    conn = db.get(ProviderConnection, attempt.connection_id) if attempt.connection_id else None
    provider = EpicProvider(config=conn.config_json if conn else {})
    try:
        auth = await provider.worker("authorize", code=code)
    except EpicError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if conn and conn.config_json.get("account", {}).get("id") != auth["account"]["id"]:
        raise HTTPException(status_code=400, detail="Reauthenticate with the Epic account already linked to this connection")
    if conn is None:
        candidates = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.provider_type == "epic")).all()
        conn = next((c for c in candidates if c.config_json.get("account", {}).get("id") == auth["account"]["id"]), None)
    if conn is None:
        conn = ProviderConnection(user_id=user.id, provider_type="epic", name="Epic Games", sync_interval_minutes=360)
        db.add(conn)
    conn.encrypted_credentials = encrypt_secret(json.dumps(auth["credentials"]))
    conn.config_json = {**(conn.config_json or {}), "account": auth["account"], "authentication_status": "connected"}
    conn.is_disconnected = False
    conn.is_enabled = True
    conn.is_paused = False
    db.commit()
    return {"id": conn.id, "account": auth["account"], "authentication_status": "connected"}


@router.get("/{conn_id}/status")
def epic_status(conn_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id or conn.provider_type != "epic":
        raise HTTPException(status_code=404, detail="Epic connection not found")
    owned = db.scalars(select(GameProviderOwnership).where(GameProviderOwnership.provider_connection_id == conn_id)).all()
    games = {}
    for record in owned:
        games.setdefault(record.game_id, []).append(record.playtime_seconds)
    known = [max(x for x in values if x is not None) for values in games.values() if any(x is not None for x in values)]
    latest = db.scalar(select(SynchronizationJob).where(SynchronizationJob.provider_connection_id == conn_id).order_by(SynchronizationJob.started_at.desc()).limit(1))
    next_at = None
    if conn.last_sync_at and conn.sync_interval_minutes > 0 and not conn.is_paused and not conn.is_disconnected:
        next_at = (conn.last_sync_at + timedelta(minutes=conn.sync_interval_minutes)).isoformat()
    return {"account": conn.config_json.get("account"), "authentication_status": "disconnected" if conn.is_disconnected else conn.config_json.get("authentication_status", "unknown"),
            "imported_games": len(games), "owned_app_records": len(owned), "games_with_playtime": len(known),
            "imported_playtime_seconds": sum(known) if known else None,
            "next_sync_at": next_at, "last_sync_at": conn.last_sync_at,
            "job": {"status": latest.status, "items_processed": latest.items_processed, "started_at": latest.started_at} if latest else None,
            "sync_details": conn.config_json.get("sync_details", {}),
            "capabilities": {"owned_games": "supported", "metadata_artwork": "supported", "historical_playtime": "community endpoint; account availability varies",
                "dlc_entitlements": "supported when returned", "acquisition_dates": "only when returned", "game_versions_platforms": "launcher asset metadata",
                "achievements": "per-game community API; may be unavailable", "cloud_save_metadata": "optional; no save downloads",
                "wishlist": "unavailable", "purchase_prices_receipts": "unavailable", "profile_picture_creation_date": "unavailable",
                "dated_sessions": "unavailable from lifetime aggregates", "recent_last_played": "only when explicitly returned", "local_install_update_state": "unavailable without a local launcher"}}


@router.post("/{conn_id}/sync")
def queue_sync(conn_id: str, tasks: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id or conn.provider_type != "epic":
        raise HTTPException(status_code=404, detail="Epic connection not found")
    if conn.is_disconnected or conn.is_paused:
        raise HTTPException(status_code=400, detail="Reconnect or resume this Epic connection first")
    tasks.add_task(sync_in_background, conn.id)
    return {"status": "queued"}
