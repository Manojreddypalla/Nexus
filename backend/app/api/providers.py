import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import decrypt_secret, encrypt_secret, validate_service_url
from app.models.core import ExternalIdentifier, LibraryItem, ProviderConnection, ProviderLibrary, User
from app.models.infrastructure import Service, SynchronizationJob
from app.providers import PROVIDER_REGISTRY
from app.providers.jellyfin import JellyfinProvider
from app.providers.steam import SteamProvider
from app.services.sync_service import SyncAlreadyRunning, run_provider_sync

router = APIRouter(prefix="/providers", tags=["providers"])


class CreateProviderRequest(BaseModel):
    provider_type: str = Field(pattern="^(steam|jellyfin|komga)$")
    name: Optional[str] = Field(default=None, max_length=120)
    base_url: Optional[str] = None
    credentials: Dict[str, Any] = Field(default_factory=dict)
    config_json: Dict[str, Any] = Field(default_factory=dict)
    sync_interval_minutes: Optional[int] = Field(default=None, ge=0, le=10080)


class TestDraftProviderRequest(BaseModel):
    provider_type: str = Field(pattern="^(steam|jellyfin|komga)$")
    base_url: Optional[str] = None
    credentials: Dict[str, Any] = Field(default_factory=dict)
    config_json: Dict[str, Any] = Field(default_factory=dict)


class UpdateProviderRequest(BaseModel):
    name: Optional[str] = None
    base_url: Optional[str] = None
    credentials: Optional[Dict[str, Any]] = None
    config_json: Optional[Dict[str, Any]] = None
    is_enabled: Optional[bool] = None
    is_paused: Optional[bool] = None
    sync_interval_minutes: Optional[int] = Field(default=None, ge=0, le=10080)
    activity_interval_seconds: Optional[int] = Field(default=None, ge=15, le=3600)


class JellyfinPasswordAuthRequest(BaseModel):
    base_url: str
    username: str
    password: str


class UpdateProviderLibraryRequest(BaseModel):
    display_name: Optional[str] = None
    icon: Optional[str] = None
    is_hidden: Optional[bool] = None
    is_sync_enabled: Optional[bool] = None
    sort_order: Optional[int] = None


class ClearProviderDataRequest(BaseModel):
    confirmation: str


def _clean_credentials(raw: Dict[str, Any]) -> Dict[str, str]:
    """Strip whitespace and preserve all credential values (including SteamID64) as strings."""
    cleaned: Dict[str, str] = {}
    for k, v in (raw or {}).items():
        if v is not None:
            s = str(v).strip()
            if s:
                cleaned[k] = s
    return cleaned


def _default_provider_name(ptype: str) -> str:
    return {"steam": "Steam", "jellyfin": "Jellyfin", "komga": "Komga"}.get(ptype, ptype.title())


def _serialize_provider(conn: ProviderConnection) -> Dict[str, Any]:
    creds = {}
    if conn.encrypted_credentials:
        try:
            creds = json.loads(decrypt_secret(conn.encrypted_credentials) or "{}")
        except Exception:
            creds = {}
    return {
        "id": conn.id,
        "provider_type": conn.provider_type,
        "name": conn.name,
        "base_url": conn.base_url,
        "has_credentials": bool(conn.encrypted_credentials),
        "steam_id": str(creds.get("steam_id")) if creds.get("steam_id") else None,
        "config_json": conn.config_json,
        "is_enabled": conn.is_enabled,
        "is_paused": conn.is_paused,
        "is_disconnected": conn.is_disconnected,
        "sync_interval_minutes": conn.sync_interval_minutes,
        "activity_interval_seconds": conn.activity_interval_seconds,
        "last_sync_at": conn.last_sync_at.isoformat() if conn.last_sync_at else None,
        "last_attempted_sync_at": conn.last_attempted_sync_at.isoformat() if conn.last_attempted_sync_at else None,
        "last_sync_status": conn.last_sync_status,
        "last_error": conn.last_error,
        "consecutive_failures": conn.consecutive_failures,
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


@router.post("/steam/openid-verify")
async def verify_steam_openid(payload: Dict[str, str]):
    """Validate Steam OpenID 2.0 assertion server-side with Steam."""
    sid = await SteamProvider.verify_openid_assertion(payload)
    if not sid:
        raise HTTPException(status_code=400, detail="Steam OpenID assertion verification failed.")
    return {"steam_id": sid, "verified": True}


@router.post("/test-draft")
async def test_draft_provider(
    payload: TestDraftProviderRequest,
    user: User = Depends(get_current_user),
):
    """Test provider credentials before saving a connection."""
    cls = PROVIDER_REGISTRY.get(payload.provider_type)
    if not cls:
        raise HTTPException(status_code=400, detail="Unsupported provider")

    clean_url = None
    if payload.base_url:
        try:
            clean_url = validate_service_url(payload.base_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    creds = _clean_credentials(payload.credentials)
    provider = cls(base_url=clean_url, credentials=creds, config=payload.config_json)
    res = await provider.test_connection()
    return {
        "ok": res.ok,
        "message": res.message,
        "response_time_ms": res.response_time_ms,
        "version": res.version,
        "details": res.details,
    }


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

    clean_creds = _clean_credentials(payload.credentials)
    enc = encrypt_secret(json.dumps(clean_creds)) if clean_creds else ""
    conn_name = (payload.name or "").strip() or _default_provider_name(payload.provider_type)
    conn = ProviderConnection(
        user_id=user.id,
        provider_type=payload.provider_type,
        name=conn_name,
        base_url=validated_url,
        encrypted_credentials=enc,
        config_json=payload.config_json,
        sync_interval_minutes=payload.sync_interval_minutes if payload.sync_interval_minutes is not None else (30 if payload.provider_type == "steam" else 60),
    )
    db.add(conn)
    db.flush()

    if payload.provider_type in ("jellyfin", "komga") and validated_url:
        db.add(
            Service(
                user_id=user.id,
                provider_connection_id=conn.id,
                name=conn_name,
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
        if conn.provider_type == "epic":
            raise HTTPException(status_code=400, detail="Use Epic's browser reauthentication flow to change Epic credentials")
        existing_creds = {}
        if conn.encrypted_credentials:
            try:
                existing_creds = json.loads(decrypt_secret(conn.encrypted_credentials) or "{}")
            except Exception:
                existing_creds = {}
        merged = {**existing_creds, **_clean_credentials(payload.credentials)}
        conn.encrypted_credentials = encrypt_secret(json.dumps(merged))
    if payload.config_json is not None:
        if conn.provider_type == "epic":
            if any(k not in {"fetch_achievements", "fetch_cloud_metadata"} or not isinstance(v, bool) for k, v in payload.config_json.items()):
                raise HTTPException(status_code=400, detail="Only Epic achievement/cloud metadata preferences can be edited; reauthenticate to change account identity")
            conn.config_json = {**(conn.config_json or {}), **payload.config_json}
        else:
            conn.config_json = payload.config_json
    if payload.is_enabled is not None:
        conn.is_enabled = payload.is_enabled
        conn.is_disconnected = not payload.is_enabled
    if payload.is_paused is not None:
        conn.is_paused = payload.is_paused
    if payload.sync_interval_minutes is not None:
        conn.sync_interval_minutes = payload.sync_interval_minutes
    if payload.activity_interval_seconds is not None:
        conn.activity_interval_seconds = payload.activity_interval_seconds
    db.commit()
    return _serialize_provider(conn)


@router.post("/jellyfin/auth-token")
async def exchange_jellyfin_password(
    payload: JellyfinPasswordAuthRequest,
    user: User = Depends(get_current_user),
):
    """Exchange Jellyfin username/password for an authorized token without storing plaintext password."""
    try:
        clean_url = validate_service_url(payload.base_url)
        result = await JellyfinProvider.authenticate_with_password(clean_url, payload.username, payload.password)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Jellyfin auth error: {exc}") from exc


@router.get("/libraries")
def list_provider_libraries(
    provider_type: Optional[str] = None,
    video_only: bool = False,
    include_hidden: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conns = db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id)).all()
    conn_ids = [c.id for c in conns]
    if not conn_ids:
        return []
    stmt = select(ProviderLibrary).where(ProviderLibrary.provider_connection_id.in_(conn_ids))
    if provider_type:
        stmt = stmt.where(ProviderLibrary.provider_type == provider_type)
    if video_only:
        stmt = stmt.where(ProviderLibrary.media_category.notin_(["books", "music", "playlists", "photos"]))
    if not include_hidden:
        stmt = stmt.where(ProviderLibrary.is_hidden.is_(False))
    libs = db.scalars(stmt.order_by(ProviderLibrary.sort_order, ProviderLibrary.original_name)).all()
    out = []
    for l in libs:
        count = db.query(LibraryItem).filter(LibraryItem.provider_library_id == l.id, LibraryItem.is_archived.is_(False)).count()
        out.append(
            {
                "id": l.id,
                "provider_connection_id": l.provider_connection_id,
                "provider_type": l.provider_type,
                "external_library_id": l.external_library_id,
                "original_name": l.original_name,
                "display_name": l.display_name or l.original_name,
                "icon": l.icon,
                "media_category": l.media_category,
                "is_hidden": l.is_hidden,
                "is_sync_enabled": l.is_sync_enabled,
                "sort_order": l.sort_order,
                "item_count": count,
            }
        )
    return out


@router.patch("/libraries/{lib_id}")
def update_provider_library(
    lib_id: str,
    payload: UpdateProviderLibraryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lib = db.get(ProviderLibrary, lib_id)
    if not lib:
        raise HTTPException(status_code=404, detail="Provider library not found")
    conn = db.get(ProviderConnection, lib.provider_connection_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider library not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(lib, k, v)
    db.commit()
    return {"id": lib.id, "display_name": lib.display_name or lib.original_name, "is_hidden": lib.is_hidden}


@router.get("/jellyfin/active-sessions")
async def get_jellyfin_active_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conns = db.scalars(
        select(ProviderConnection).where(
            ProviderConnection.user_id == user.id,
            ProviderConnection.provider_type == "jellyfin",
            ProviderConnection.is_enabled.is_(True),
            ProviderConnection.is_disconnected.is_(False),
        )
    ).all()
    all_sessions = []
    for c in conns:
        creds = json.loads(decrypt_secret(c.encrypted_credentials) or "{}") if c.encrypted_credentials else {}
        jf = JellyfinProvider(base_url=c.base_url, credentials=creds, config=c.config_json)
        sessions = await jf.fetch_active_sessions()
        for s in sessions:
            s["server_name"] = c.name
            all_sessions.append(s)
    return all_sessions


@router.post("/{conn_id}/clear-data")
def clear_provider_data(
    conn_id: str,
    payload: ClearProviderDataRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.confirmation != "CONFIRM_CLEAR_PROVIDER":
        raise HTTPException(status_code=400, detail="Explicit confirmation required")
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    links = db.scalars(select(ExternalIdentifier).where(ExternalIdentifier.provider_connection_id == conn.id)).all()
    removed = 0
    for link in links:
        item = db.get(LibraryItem, link.library_item_id)
        if item:
            db.delete(item)
            removed += 1
    db.commit()
    return {"removed": removed}


@router.post("/{conn_id}/diagnose")
async def diagnose_provider(
    conn_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.get(ProviderConnection, conn_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider connection not found")
    if conn.provider_type != "jellyfin":
        raise HTTPException(status_code=400, detail="Diagnostics currently supported for Jellyfin")
    creds = json.loads(decrypt_secret(conn.encrypted_credentials) or "{}") if conn.encrypted_credentials else {}
    jf = JellyfinProvider(base_url=conn.base_url, credentials=creds, config=conn.config_json)
    return await jf.diagnose()


@router.post("/webhooks/jellyfin")
async def jellyfin_webhook(
    request: Request,
    secret: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """Optional Jellyfin Webhook receiver to trigger targeted queue refresh."""
    conns = db.scalars(
        select(ProviderConnection).where(
            ProviderConnection.provider_type == "jellyfin",
            ProviderConnection.is_enabled.is_(True),
            ProviderConnection.is_disconnected.is_(False),
        )
    ).all()
    from app.services.sync_service import _sync_jellyfin_queues
    refreshed = 0
    for c in conns:
        expected = (c.config_json or {}).get("webhook_secret")
        if expected and secret != expected:
            continue
        creds = json.loads(decrypt_secret(c.encrypted_credentials) or "{}") if c.encrypted_credentials else {}
        jf = JellyfinProvider(base_url=c.base_url, credentials=creds, config=c.config_json)
        await _sync_jellyfin_queues(db, c, jf)
        refreshed += 1
    db.commit()
    return {"received": True, "refreshed": refreshed}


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
    if conn.provider_type == "epic" and res.ok:
        conn.encrypted_credentials = encrypt_secret(json.dumps(provider.credentials))
        conn.config_json = {**conn.config_json, "authentication_status": "connected"}
        db.commit()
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
    try:
        job = await run_provider_sync(db, conn, sync_mode=sync_mode)
    except SyncAlreadyRunning as exc:
        raise HTTPException(status_code=409, detail=str(exc))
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
    if conn.provider_type == "epic":
        conn.encrypted_credentials = ""
        conn.config_json = {**conn.config_json, "authentication_status": "disconnected"}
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
