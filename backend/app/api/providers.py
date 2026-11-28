import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import decrypt_secret, encrypt_secret, validate_service_url
from app.models.core import ProviderConnection, User
from app.models.infrastructure import Service, SynchronizationJob
from app.providers import PROVIDER_REGISTRY
from app.providers.steam import SteamProvider
from app.services.sync_service import run_provider_sync

router = APIRouter(prefix="/providers", tags=["providers"])


class CreateProviderRequest(BaseModel):
    provider_type: str = Field(pattern="^(steam|jellyfin|komga)$")
    name: str = Field(min_length=1, max_length=120)
    base_url: Optional[str] = None
    credentials: Dict[str, Any] = Field(default_factory=dict)
    config_json: Dict[str, Any] = Field(default_factory=dict)
    sync_interval_minutes: int = Field(default=60, ge=0, le=10080)


class UpdateProviderRequest(BaseModel):
    name: Optional[str] = None
    base_url: Optional[str] = None
    credentials: Optional[Dict[str, Any]] = None
    config_json: Optional[Dict[str, Any]] = None
    is_enabled: Optional[bool] = None
    sync_interval_minutes: Optional[int] = Field(default=None, ge=0, le=10080)


def _serialize_provider(conn: ProviderConnection) -> Dict[str, Any]:
    # Never expose raw credentials or API keys to frontend JS!
    return {
        "id": conn.id,
        "provider_type": conn.provider_type,
        "name": conn.name,
        "base_url": conn.base_url,
        "has_credentials": bool(conn.encrypted_credentials),
        "config_json": conn.config_json,
        "is_enabled": conn.is_enabled,
        "is_disconnected": conn.is_disconnected,
        "sync_interval_minutes": conn.sync_interval_minutes,
        "last_sync_at": conn.last_sync_at.isoformat() if conn.last_sync_at else None,
        "last_sync_status": conn.last_sync_status,
        "last_error": conn.last_error,
    }


@router.get("")
def list_providers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conns = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id)).all()
    return [_serialize_provider(c) for c in conns]


@router.get("/steam/openid-url")
def get_steam_openid_url(return_to: str = Query(...), realm: str = Query(...)):
    return {"url": SteamProvider.build_openid_login_url(return_to=return_to, realm=realm)}


@router.get("/steam/openid-extract")
def extract_steam_openid_id(claimed_id: str = Query(...)):
    sid = SteamProvider.extract_steamid_from_claimed_id(claimed_id)
    if not sid:
        raise HTTPException(status_code=400, detail="Invalid Steam OpenID claimed_id")
    return {"steam_id": sid}


@router.delete("/{conn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_provider(
    conn_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a provider connection without deleting any imported or user-edited library items."""
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    db.delete(conn)
    db.commit()


@router.post("", status_code=status.HTTP_201_CREATED)
def create_provider(
    payload: CreateProviderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    validated_url = None
    if payload.base_url:
        try:
            validated_url = validate_service_url(payload.base_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    enc = encrypt_secret(json.dumps(payload.credentials)) if payload.credentials else ""
    conn = ProviderConnection(
        user_id=user.id,
        provider_type=payload.provider_type,
        name=payload.name,
        base_url=validated_url,
        encrypted_credentials=enc,
        config_json=payload.config_json,
        sync_interval_minutes=payload.sync_interval_minutes,
    )
    db.add(conn)
    db.flush()

    if payload.provider_type in ("jellyfin", "komga") and validated_url:
        db.add(
            Service(
                user_id=user.id,
                provider_connection_id=conn.id,
                name=payload.name,
                service_type=payload.provider_type,
                url=validated_url,
                status="unknown",
            )
        )
    db.commit()
    return _serialize_provider(conn)


@router.patch("/{conn_id}")
def update_provider(
    conn_id: str,
    payload: UpdateProviderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    if payload.name is not None:
        conn.name = payload.name
    if payload.base_url is not None:
        try:
            conn.base_url = validate_service_url(payload.base_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.credentials is not None:
        conn.encrypted_credentials = encrypt_secret(json.dumps(payload.credentials))
    if payload.config_json is not None:
        conn.config_json = payload.config_json
    if payload.is_enabled is not None:
        conn.is_enabled = payload.is_enabled
        conn.is_disconnected = not payload.is_enabled
    if payload.sync_interval_minutes is not None:
        conn.sync_interval_minutes = payload.sync_interval_minutes
    db.commit()
    return _serialize_provider(conn)


@router.post("/{conn_id}/test")
async def test_provider_connection(
    conn_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    cls = PROVIDER_REGISTRY.get(conn.provider_type)
    if not cls:
        raise HTTPException(status_code=400, detail="Unsupported provider")
    creds = json.loads(decrypt_secret(conn.encrypted_credentials) or "{}") if conn.encrypted_credentials else {}
    provider = cls(base_url=conn.base_url, credentials=creds, config=conn.config_json)
    res = await provider.test_connection()
    return {
        "ok": res.ok,
        "message": res.message,
        "response_time_ms": res.response_time_ms,
        "version": res.version,
        "details": res.details,
    }


@router.post("/{conn_id}/sync")
async def sync_provider(
    conn_id: str,
    sync_mode: str = "incremental",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    if conn.is_disconnected:
        raise HTTPException(status_code=400, detail="Provider is disconnected")
    job = await run_provider_sync(db, conn, sync_mode=sync_mode)
    return {
        "job_id": job.id,
        "status": job.status,
        "items_processed": job.items_processed,
        "items_created": job.items_created,
        "items_updated": job.items_updated,
        "error_summary": job.error_summary,
    }


@router.post("/{conn_id}/disconnect")
def disconnect_provider(
    conn_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Disconnect a provider without deleting any imported or user-edited library items."""
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    conn.is_enabled = False
    conn.is_disconnected = True
    db.commit()
    return _serialize_provider(conn)


@router.get("/{conn_id}/jobs")
def get_provider_jobs(
    conn_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    jobs = db.scalars(
        select(SynchronizationJob)
        .where(SynchronizationJob.provider_connection_id == conn.id)
        .order_by(SynchronizationJob.started_at.desc())
        .limit(20)
    ).all()
    return [
        {
            "id": j.id,
            "status": j.status,
            "sync_mode": j.sync_mode,
            "items_processed": j.items_processed,
            "items_created": j.items_created,
            "items_updated": j.items_updated,
            "started_at": j.started_at.isoformat(),
            "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            "error_summary": j.error_summary,
            "logs": [{"level": l.level, "message": l.message, "created_at": l.created_at.isoformat()} for l in j.logs],
        }
        for j in jobs
    ]
