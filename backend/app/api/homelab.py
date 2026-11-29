import asyncio
import hashlib
import json
import re
import secrets
import shlex
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import SessionLocal, get_db
from app.core.security import decode_access_token, decrypt_secret, encrypt_secret, sanitize_log_message, validate_service_url, verify_password
from app.models.core import User
from app.models.homelab import AvailabilityMonitor, AvailabilitySample, HostSample, ManagedHost, ManagementApproval, ManagementAudit
from app.services.homelab_service import INTERVALS, check_monitor, credentials, refresh_host
from app.services.ssh_manager import SSHFailure, management_command, probe_key, ssh_manager
from app.services.samba_service import samba_operation

router = APIRouter(prefix="/homelab", tags=["homelab"])


class HostAddress(BaseModel):
    hostname: str = Field(min_length=1, max_length=255, pattern=r"^[A-Za-z0-9.:_-]+$")
    port: int = Field(default=22, ge=1, le=65535)


class SaveHost(HostAddress):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=1, max_length=128)
    host_key_fingerprint: str = Field(pattern=r"^SHA256:[A-Za-z0-9+/]{43}$")
    password: Optional[SecretStr] = None
    private_key: Optional[SecretStr] = None
    passphrase: Optional[SecretStr] = None


class HostSettings(BaseModel):
    is_enabled: Optional[bool] = None
    management_enabled: Optional[bool] = None
    terminal_enabled: Optional[bool] = None
    config_json: Optional[dict] = None
    current_password: Optional[SecretStr] = None


class Action(BaseModel):
    kind: str = Field(pattern="^(container|service|compose)$")
    target: str = Field(min_length=1, max_length=255)
    action: str = Field(pattern="^(start|stop|restart|pause|unpause)$")


class ApproveAction(Action):
    current_password: SecretStr
    confirmed: bool


class ExecuteAction(Action):
    approval: str


class MonitorInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(max_length=512)
    kind: str = Field(default="http", pattern="^(http|tcp|ssh)$")
    host_id: Optional[str] = None
    interval_seconds: int = Field(default=60, ge=30, le=86400)


class SambaShare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,63}$")
    path: str = Field(min_length=2, max_length=4096, pattern=r"^/[^\x00-\x1f%]+$")
    username: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_.\-]{0,31}$")
    read_only: bool = True


class ApproveSambaShare(SambaShare):
    configuration_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: bool
    current_password: SecretStr


class ExecuteSambaShare(SambaShare):
    configuration_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    approval: str


def owned_host(db, user, host_id):
    host = db.get(ManagedHost, host_id)
    if not host or host.user_id != user.id:
        raise HTTPException(status_code=404, detail="Server not found")
    return host


def public_host(host):
    result = {key: getattr(host, key) for key in ("id", "name", "hostname", "port", "username", "host_key_fingerprint", "is_enabled", "management_enabled", "terminal_enabled", "config_json", "status", "last_error", "last_success_at", "last_attempt_at")}
    data = host.snapshot_json or {}
    hardware = data.get("hardware", {})
    network = data.get("network", {})
    result["snapshot"] = {**hardware, "ram_used_bytes": hardware.get("memory_used_bytes"), "ram_total_bytes": hardware.get("memory_total_bytes"),
        "network_rx_bytes": sum(x.get("rx_bytes", 0) for x in network.get("counters", {}).values()) if network.get("counters") else None,
        "network_tx_bytes": sum(x.get("tx_bytes", 0) for x in network.get("counters", {}).values()) if network.get("counters") else None,
        "disks": data.get("storage", {}).get("mounts", []), "containers": data.get("docker", {}).get("containers", []),
        "compose_stacks": data.get("docker", {}).get("compose", []), "services": [{**x, "unit": x["name"], "active_state": x["active"], "active": x["active"] == "active"} for x in data.get("services", {}).get("services", [])],
        "smb_shares": data.get("smb", {}).get("shares", []), "timestamps": data.get("timestamps", {})}
    return result


def reauthenticate(user, password):
    if not password or not verify_password(password.get_secret_value(), user.password_hash):
        raise HTTPException(status_code=403, detail="Confirm your Nexus account password")


async def background_refresh(host_id):
    with SessionLocal() as db:
        host = db.get(ManagedHost, host_id)
        if host and host.is_enabled:
            await refresh_host(db, host, force=True)


@router.post("/host-key")
async def host_key(payload: HostAddress, user: User = Depends(get_current_user)):
    try:
        return await asyncio.to_thread(probe_key, payload.hostname, payload.port)
    except Exception:
        raise HTTPException(status_code=502, detail="SSH key discovery failed; verify address and port")


@router.get("/hosts")
def hosts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [public_host(x) for x in db.scalars(select(ManagedHost).where(ManagedHost.user_id == user.id))]


@router.post("/hosts", status_code=201)
def add_host(payload: SaveHost, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not payload.password and not payload.private_key:
        raise HTTPException(status_code=422, detail="Provide an SSH password or private key")
    if db.scalar(select(ManagedHost.id).where(ManagedHost.user_id == user.id, ManagedHost.hostname == payload.hostname, ManagedHost.port == payload.port, ManagedHost.username == payload.username)):
        raise HTTPException(status_code=409, detail="This SSH connection already exists")
    secret = {k: getattr(payload, k).get_secret_value() for k in ("password", "private_key", "passphrase") if getattr(payload, k)}
    host = ManagedHost(user_id=user.id, name=payload.name, hostname=payload.hostname, port=payload.port,
        username=payload.username, host_key_fingerprint=payload.host_key_fingerprint,
        encrypted_credentials=encrypt_secret(json.dumps(secret)), config_json={"intervals": INTERVALS, "retention_days": 14, "allowed_services": []})
    db.add(host)
    db.commit()
    return public_host(host)


@router.put("/hosts/{host_id}/connection")
def update_connection(host_id: str, payload: SaveHost, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    for key in ("name", "hostname", "port", "username", "host_key_fingerprint"):
        setattr(host, key, getattr(payload, key))
    if payload.password or payload.private_key:
        secret = {k: getattr(payload, k).get_secret_value() for k in ("password", "private_key", "passphrase") if getattr(payload, k)}
        host.encrypted_credentials = encrypt_secret(json.dumps(secret))
    ssh_manager.disconnect(host.id)
    db.commit()
    return public_host(host)


@router.patch("/hosts/{host_id}")
def settings(host_id: str, payload: HostSettings, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    if payload.management_enabled is not None or payload.terminal_enabled is not None or payload.config_json is not None:
        reauthenticate(user, payload.current_password)
    if payload.config_json is not None:
        config = payload.config_json
        if set(config) - {"intervals", "features", "retention_days", "allowed_services", "alerts_enabled", "temperature_limit_c", "storage_free_percent"}:
            raise HTTPException(status_code=422, detail="Unsupported monitoring setting")
        intervals = config.get("intervals", {})
        if not isinstance(intervals, dict) or any(k not in INTERVALS or type(v) is not int or v < INTERVALS[k] or v > 86400 for k, v in intervals.items()):
            raise HTTPException(status_code=422, detail="Monitoring interval is outside allowed bounds")
        if not isinstance(config.get("retention_days", 14), int) or not 1 <= config.get("retention_days", 14) <= 90:
            raise HTTPException(status_code=422, detail="Retention must be 1–90 days")
        if not isinstance(config.get("features", {}), dict) or any(k not in INTERVALS or not isinstance(v, bool) for k, v in config.get("features", {}).items()):
            raise HTTPException(status_code=422, detail="Features must map known monitoring categories to booleans")
        if not isinstance(config.get("allowed_services", []), list):
            raise HTTPException(status_code=422, detail="Service allowlist must be a list")
        if not isinstance(config.get("temperature_limit_c", 80), (int, float)) or not 30 <= config.get("temperature_limit_c", 80) <= 120:
            raise HTTPException(status_code=422, detail="Invalid temperature alert threshold")
        if not isinstance(config.get("storage_free_percent", 5), (int, float)) or not 1 <= config.get("storage_free_percent", 5) <= 50:
            raise HTTPException(status_code=422, detail="Invalid storage alert threshold")
        if not isinstance(config.get("alerts_enabled", False), bool):
            raise HTTPException(status_code=422, detail="Alert enablement must be a boolean")
        if any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_.@-]+\.service", x) for x in config.get("allowed_services", [])):
            raise HTTPException(status_code=422, detail="Invalid service allowlist")
        host.config_json = {**host.config_json, **config}
    for key in ("is_enabled", "management_enabled", "terminal_enabled"):
        if getattr(payload, key) is not None:
            setattr(host, key, getattr(payload, key))
    if not host.is_enabled:
        ssh_manager.disconnect(host.id)
    db.commit()
    return public_host(host)


@router.post("/hosts/{host_id}/discover")
@router.post("/hosts/{host_id}/refresh")
def discover(host_id: str, tasks: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    if not host.is_enabled:
        raise HTTPException(status_code=400, detail="Enable this SSH connection before discovery")
    tasks.add_task(background_refresh, host.id)
    return {"status": "queued"}


@router.post("/hosts/{host_id}/disconnect")
def disconnect(host_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    host.is_enabled = False
    ssh_manager.disconnect(host.id)
    db.commit()
    return public_host(host)


@router.get("/hosts/{host_id}/snapshot")
def snapshot(host_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    return {"host": public_host(host), "data": host.snapshot_json}


@router.get("/hosts/{host_id}/history")
def history(host_id: str, category: str = "hardware", hours: int = 24, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_host(db, user, host_id)
    if category not in INTERVALS or not 1 <= hours <= 2160:
        raise HTTPException(status_code=422, detail="Invalid history range or category")
    samples = db.scalars(select(HostSample).where(HostSample.host_id == host_id, HostSample.category == category,
        HostSample.observed_at >= datetime.now(timezone.utc) - timedelta(hours=hours)).order_by(HostSample.observed_at.desc()).limit(2000)).all()
    return [{"observed_at": x.observed_at, "data": x.data_json} for x in reversed(samples)]


def action_commands(host, payload):
    if not host.is_enabled or not host.management_enabled:
        raise HTTPException(status_code=403, detail="Management is disabled for this server")
    containers = host.snapshot_json.get("docker", {}).get("containers", [])
    if payload.kind == "compose":
        if payload.action not in ("start", "stop", "restart"):
            raise HTTPException(status_code=422, detail="Unsupported stack action")
        targets = [x["id"] for x in containers if x.get("compose_project") == payload.target]
        if not targets:
            raise HTTPException(status_code=404, detail="Discovered Compose stack not found")
        return [management_command("container", x, payload.action, []) for x in targets]
    if payload.kind == "container" and payload.target not in {x["id"] for x in containers}:
        raise HTTPException(status_code=404, detail="Discovered container not found")
    try:
        return [management_command(payload.kind, payload.target, payload.action, host.config_json.get("allowed_services", []))]
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


def action_hash(action, commands):
    return hashlib.sha256(json.dumps({**{k: getattr(action, k) for k in ("kind", "target", "action")}, "commands": commands}, sort_keys=True).encode()).hexdigest()


@router.post("/hosts/{host_id}/actions/approve")
def approve(host_id: str, payload: ApproveAction, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    reauthenticate(user, payload.current_password)
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="Confirm this specific disruptive operation")
    commands = action_commands(host, payload)
    ticket = secrets.token_urlsafe(32)
    db.add(ManagementApproval(id=hashlib.sha256(ticket.encode()).hexdigest(), user_id=user.id, host_id=host.id,
        payload_hash=action_hash(payload, commands), expires_at=datetime.now(timezone.utc) + timedelta(seconds=90)))
    db.commit()
    return {"approval": ticket, "expires_in_seconds": 90, "operation_count": len(commands)}


@router.post("/hosts/{host_id}/actions/execute")
async def execute(host_id: str, payload: ExecuteAction, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    commands = action_commands(host, payload)
    approval = db.get(ManagementApproval, hashlib.sha256(payload.approval.encode()).hexdigest())
    if not approval or approval.user_id != user.id or approval.host_id != host.id or approval.payload_hash != action_hash(payload, commands):
        raise HTTPException(status_code=403, detail="Action approval does not match this operation")
    changed = db.execute(update(ManagementApproval).where(ManagementApproval.id == approval.id, ManagementApproval.consumed.is_(False),
        ManagementApproval.expires_at > datetime.now(timezone.utc)).values(consumed=True).execution_options(synchronize_session=False)).rowcount
    db.commit()
    if not changed:
        raise HTTPException(status_code=403, detail="Action approval expired or was already used")
    results = []
    secret = credentials(host)
    category = "services" if payload.kind == "service" else "docker"
    previous_observation = host.snapshot_json.get("timestamps", {}).get(category)
    try:
        for command in commands:
            sudo_input = secret.get("password", "") + "\n" if command.startswith("sudo ") and secret.get("password") else None
            if sudo_input is None:
                code, _, stderr = await asyncio.to_thread(ssh_manager.run, host, secret, command)
            else:
                code, _, stderr = await asyncio.to_thread(ssh_manager.run, host, secret, command, input_text=sudo_input)
            result = {"exit_code": code}
            if code:
                result["error"] = sanitize_log_message(stderr, list(secret.values()))[-500:] or "The server rejected the command"
            results.append(result)
            if code:
                break
        await refresh_host(db, host, force=True)
    except SSHFailure as exc:
        results.append({"error": str(exc)})
    # Report observed state; never claim success solely from command dispatch.
    observed = host.snapshot_json.get("services" if payload.kind == "service" else "docker", {})
    expected = {"start": "running", "restart": "running", "unpause": "running", "pause": "paused", "stop": "exited"}
    targets = [x for x in observed.get("containers", []) if (x["id"] == payload.target if payload.kind == "container" else x.get("compose_project") == payload.target)]
    service = next((x for x in observed.get("services", []) if x["name"] == payload.target), None)
    verified = bool(service and service["active"] == ("inactive" if payload.action == "stop" else "active")) if payload.kind == "service" else bool(targets and all(x["state"] == expected[payload.action] for x in targets))
    fresh_observation = host.snapshot_json.get("timestamps", {}).get(category)
    verified = verified and bool(fresh_observation and fresh_observation != previous_observation) and host.status == "online" and all(x.get("exit_code") == 0 for x in results)
    result = {"verified": verified, "commands": results, "observed_at": host.last_success_at.isoformat() if host.last_success_at else None, "observed": observed}
    db.add(ManagementAudit(host_id=host.id, user_id=user.id, action=f"{payload.kind}:{payload.action}", target=payload.target, result_json=result))
    db.commit()
    return result


@router.get("/hosts/{host_id}/logs")
async def logs(host_id: str, kind: str, target: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    if not host.is_enabled:
        raise HTTPException(status_code=403, detail="Enable this SSH connection before reading logs")
    if kind == "container" and re.fullmatch(r"[a-f0-9]{12,64}", target):
        cmd = shlex.join(["docker", "logs", "--tail", "200", "--timestamps", target])
    elif kind == "service" and re.fullmatch(r"[A-Za-z0-9_.@-]+\.service", target):
        cmd = shlex.join(["journalctl", "-u", target, "-n", "200", "--no-pager", "-o", "short-iso"])
    else:
        raise HTTPException(status_code=422, detail="Invalid log resource")
    secret = credentials(host)
    try:
        code, stdout, stderr = await asyncio.to_thread(ssh_manager.run, host, secret, cmd)
    except SSHFailure as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    text = sanitize_log_message(stdout + stderr, list(secret.values()))[-64000:]
    return {"exit_code": code, "text": text, "lines": text.splitlines()}


@router.get("/hosts/{host_id}/logs/stream")
async def stream_logs(host_id: str, kind: str, target: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = owned_host(db, user, host_id)
    if not host.is_enabled:
        raise HTTPException(status_code=403, detail="Enable this SSH connection before streaming logs")
    if kind == "container" and re.fullmatch(r"[a-f0-9]{12,64}", target):
        command = shlex.join(["docker", "logs", "--follow", "--since", "10s", "--tail", "100", "--timestamps", target])
    elif kind == "service" and re.fullmatch(r"[A-Za-z0-9_.@-]+\.service", target):
        command = shlex.join(["journalctl", "-u", target, "-f", "-n", "100", "--no-pager", "-o", "short-iso"])
    else:
        raise HTTPException(status_code=422, detail="Invalid log resource")
    secret = credentials(host)
    release = None
    try:
        release = ssh_manager.reserve_stream(host.id)
        client, _ = await asyncio.to_thread(ssh_manager.connect, host, secret)
        _, stdout, _ = await asyncio.to_thread(client.exec_command, command, timeout=15)
    except Exception:
        if release:
            release()
        raise HTTPException(status_code=502, detail="SSH live logs are unavailable or the streaming limit was reached")
    channel = stdout.channel
    async def events():
        import time
        deadline = time.monotonic() + 120
        try:
            while time.monotonic() < deadline and not channel.closed:
                if channel.recv_ready() or channel.recv_stderr_ready():
                    content = channel.recv(8192) if channel.recv_ready() else channel.recv_stderr(8192)
                    safe = sanitize_log_message(content.decode(errors="replace"), list(secret.values()))
                    yield "data: " + json.dumps({"text": safe}) + "\n\n"
                elif channel.exit_status_ready():
                    break
                else:
                    yield ": keepalive\n\n"
                    await asyncio.sleep(1)
        finally:
            channel.close()
            release()
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@router.websocket("/hosts/{host_id}/terminal")
async def terminal(websocket: WebSocket, host_id: str):
    # Tokens are sent in the first frame, never the URL/access log. Terminal access
    # is separate from fixed management actions and requires fresh reauthentication.
    await websocket.accept()
    channel = None
    release = None
    try:
        auth = await asyncio.wait_for(websocket.receive_json(), timeout=15)
        identity = decode_access_token(auth.get("token", ""))
        with SessionLocal() as db:
            user = db.get(User, identity.get("sub")) if identity else None
            host = db.get(ManagedHost, host_id)
            if not user or not user.is_active or not host or host.user_id != user.id or not host.is_enabled or not host.terminal_enabled:
                await websocket.close(code=1008)
                return
            if not verify_password(auth.get("password", ""), user.password_hash):
                await websocket.close(code=1008)
                return
            secret = credentials(host)
            release = ssh_manager.reserve_stream(host.id)
            client, _ = await asyncio.to_thread(ssh_manager.connect, host, secret)
            channel = await asyncio.to_thread(client.invoke_shell, term="xterm", width=100, height=30)
            db.add(ManagementAudit(host_id=host.id, user_id=user.id, action="terminal:open", target=host.hostname, result_json={"reauthenticated": True}))
            db.commit()
        import time
        last_input = time.monotonic()
        while time.monotonic() - last_input < 300 and not channel.closed:
            if channel.recv_ready():
                await websocket.send_text(channel.recv(8192).decode(errors="replace"))
            try:
                text = await asyncio.wait_for(websocket.receive_text(), timeout=0.2)
                if len(text) > 8192:
                    break
                await asyncio.to_thread(channel.sendall, text)
                last_input = time.monotonic()
            except asyncio.TimeoutError:
                if channel.exit_status_ready():
                    break
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    except Exception:
        try:
            await websocket.send_text("SSH terminal connection closed or unavailable.")
        except Exception:
            pass
    finally:
        if channel:
            channel.close()
        if release:
            release()
        try:
            await websocket.close()
        except Exception:
            pass


@router.get("/hosts/{host_id}/audit")
def audit(host_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_host(db, user, host_id)
    return [{"at": x.occurred_at, "action": x.action, "target": x.target, "result": x.result_json} for x in db.scalars(
        select(ManagementAudit).where(ManagementAudit.host_id == host_id).order_by(ManagementAudit.occurred_at.desc()).limit(100))]


def samba_host(db, user, host_id):
    host = owned_host(db, user, host_id)
    if not host.is_enabled or not host.management_enabled:
        raise HTTPException(status_code=403, detail="Enable management on this server before adding storage shares")
    return host


def samba_payload(payload):
    return payload.model_dump(include={"name", "path", "username", "read_only", "configuration_hash"})


def samba_hash(payload):
    return hashlib.sha256(json.dumps(samba_payload(payload), sort_keys=True).encode()).hexdigest()


@router.get("/hosts/{host_id}/smb/options")
async def samba_options(host_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = samba_host(db, user, host_id)
    try:
        return await samba_operation(host, {"operation": "inspect"})
    except SSHFailure as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.post("/hosts/{host_id}/smb/preview")
async def preview_samba_share(host_id: str, payload: SambaShare, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = samba_host(db, user, host_id)
    try:
        return await samba_operation(host, {"operation": "preview", **samba_payload(payload)})
    except SSHFailure as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/hosts/{host_id}/smb/approve")
async def approve_samba_share(host_id: str, payload: ApproveSambaShare, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = samba_host(db, user, host_id)
    reauthenticate(user, payload.current_password)
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="Confirm this storage share and its permissions")
    try:
        preview = await samba_operation(host, {"operation": "preview", **samba_payload(payload)})
    except SSHFailure as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if preview["configuration_hash"] != payload.configuration_hash or preview["share"] != payload.model_dump(include={"name", "path", "username", "read_only"}):
        raise HTTPException(status_code=409, detail="The storage path or Samba configuration changed; review the share again")
    ticket = secrets.token_urlsafe(32)
    db.add(ManagementApproval(id=hashlib.sha256(ticket.encode()).hexdigest(), user_id=user.id, host_id=host.id,
        payload_hash=samba_hash(payload), expires_at=datetime.now(timezone.utc) + timedelta(seconds=90)))
    db.commit()
    return {"approval": ticket, "expires_in_seconds": 90}


@router.post("/hosts/{host_id}/smb/execute")
async def execute_samba_share(host_id: str, payload: ExecuteSambaShare, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    host = samba_host(db, user, host_id)
    approval = db.get(ManagementApproval, hashlib.sha256(payload.approval.encode()).hexdigest())
    if not approval or approval.user_id != user.id or approval.host_id != host.id or approval.payload_hash != samba_hash(payload):
        raise HTTPException(status_code=403, detail="Share approval does not match these settings")
    changed = db.execute(update(ManagementApproval).where(ManagementApproval.id == approval.id,
        ManagementApproval.consumed.is_(False), ManagementApproval.expires_at > datetime.now(timezone.utc))
        .values(consumed=True).execution_options(synchronize_session=False)).rowcount
    db.commit()
    if not changed:
        raise HTTPException(status_code=403, detail="Share approval expired or was already used")
    try:
        previous = host.snapshot_json.get("timestamps", {}).get("smb")
        result = await samba_operation(host, {"operation": "create", **samba_payload(payload)})
        await refresh_host(db, host, force=True)
        shares = host.snapshot_json.get("smb", {}).get("shares", [])
        observed_at = host.snapshot_json.get("timestamps", {}).get("smb")
        result["verified"] = bool(result.get("verified") and host.status == "online" and observed_at and observed_at != previous
            and any(share.get("name") == payload.name and share.get("path") == payload.path for share in shares))
    except SSHFailure as error:
        result = {"verified": False, "error": str(error)}
    db.add(ManagementAudit(host_id=host.id, user_id=user.id, action="smb:create", target=payload.name, result_json=result))
    db.commit()
    if not result.get("verified"):
        raise HTTPException(status_code=502, detail=result.get("error") or "Share creation was attempted; inspect the share list and audit before retrying")
    return result


class CompatibleAction(BaseModel):
    action: str
    confirmed: bool = False
    current_password: Optional[SecretStr] = None


async def compatible_action(host_id, kind, target, payload, user, db):
    reauthenticate(user, payload.current_password)
    request = ApproveAction(kind=kind, target=target, action=payload.action, confirmed=payload.confirmed, current_password=payload.current_password)
    ticket = approve(host_id, request, user, db)
    result = await execute(host_id, ExecuteAction(kind=kind, target=target, action=payload.action, approval=ticket["approval"]), user, db)
    if not result["verified"]:
        raise HTTPException(status_code=502, detail="Operation was attempted but the resulting state could not be verified; inspect monitoring and audit logs")
    return {"ok": True, "status": "inactive" if kind == "service" and payload.action == "stop" else "exited" if payload.action == "stop" else "running", **result}


@router.post("/hosts/{host_id}/containers/{container_id}/action")
async def container_action(host_id: str, container_id: str, payload: CompatibleAction, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return await compatible_action(host_id, "container", container_id, payload, user, db)


@router.post("/hosts/{host_id}/services/{unit}/action")
async def service_action(host_id: str, unit: str, payload: CompatibleAction, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return await compatible_action(host_id, "service", unit, payload, user, db)


@router.get("/hosts/{host_id}/containers/{container_id}/logs")
async def container_logs(host_id: str, container_id: str, tail: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = await logs(host_id, "container", container_id, user, db)
    result["lines"] = result["lines"][-min(200, max(1, tail)):]
    return result


@router.get("/alerts")
def alerts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = []
    for host in db.scalars(select(ManagedHost).where(ManagedHost.user_id == user.id, ManagedHost.is_enabled.is_(True))):
        config = host.config_json or {}
        if not config.get("alerts_enabled", False):
            continue
        base = {"host_id": host.id, "host_name": host.name, "observed_at": host.last_success_at}
        if host.status not in ("online", "unknown"):
            result.append({**base, "kind": "host_unreachable", "message": host.last_error, "severity": "warning"})
        data = host.snapshot_json or {}
        temp = data.get("hardware", {}).get("temperature_c")
        if temp is not None and temp >= config.get("temperature_limit_c", 80):
            result.append({**base, "kind": "high_temperature", "message": f"Temperature {temp} C", "severity": "warning"})
        for disk in data.get("storage", {}).get("mounts", []):
            if disk.get("total_bytes") and disk.get("free_bytes", 0) / disk["total_bytes"] * 100 < config.get("storage_free_percent", 5):
                result.append({**base, "kind": "low_storage", "message": f"Low free space: {disk['target']}", "severity": "critical"})
        for container in data.get("docker", {}).get("containers", []):
            if container.get("health") == "unhealthy":
                result.append({**base, "kind": "unhealthy_container", "message": container["name"], "severity": "warning"})
    return result


@router.get("/monitors")
def monitors(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = []
    for monitor in db.scalars(select(AvailabilityMonitor).where(AvailabilityMonitor.user_id == user.id)):
        since = datetime.now(timezone.utc) - timedelta(days=30)
        scope = (AvailabilitySample.monitor_id == monitor.id, AvailabilitySample.observed_at >= since)
        counts = dict(db.execute(select(AvailabilitySample.status, func.count()).where(*scope).group_by(AvailabilitySample.status)).all())
        total = sum(counts.values())
        latest = db.scalar(select(AvailabilitySample).where(*scope).order_by(AvailabilitySample.observed_at.desc()).limit(1))
        last_success = db.scalar(select(func.max(AvailabilitySample.observed_at)).where(AvailabilitySample.monitor_id == monitor.id, AvailabilitySample.status == "online"))
        transitions = select(AvailabilitySample.observed_at.label("at"), AvailabilitySample.status.label("status"),
            func.lag(AvailabilitySample.status).over(order_by=AvailabilitySample.observed_at).label("previous")).where(*scope).subquery()
        outages = db.execute(select(transitions.c.at, transitions.c.status).where(transitions.c.status != "online",
            or_(transitions.c.previous == "online", transitions.c.previous.is_(None))).order_by(transitions.c.at.desc()).limit(100)).all()
        result.append({"id": monitor.id, "name": monitor.name, "url": monitor.url, "kind": monitor.kind, "host_id": monitor.host_id,
            "status": monitor.status, "last_checked_at": monitor.last_checked_at, "interval_seconds": monitor.interval_seconds,
            "is_enabled": monitor.is_enabled, "last_success_at": last_success,
            "availability_percent": round(100 * counts.get("online", 0) / total, 2) if total else None,
            "latency_ms": latest.latency_ms if latest else None,
            "outages": [{"at": at, "status": state} for at, state in reversed(outages)],
            "measurement": "percentage of observed checks; missing checks are unknown"})
    return result


@router.get("/monitors/{monitor_id}/history")
def monitor_history(monitor_id: str, hours: int = 24, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    monitor = db.get(AvailabilityMonitor, monitor_id)
    if not monitor or monitor.user_id != user.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    if not 1 <= hours <= 720:
        raise HTTPException(status_code=422, detail="History range must be 1–720 hours")
    samples = db.scalars(select(AvailabilitySample).where(AvailabilitySample.monitor_id == monitor.id,
        AvailabilitySample.observed_at >= datetime.now(timezone.utc) - timedelta(hours=hours)).order_by(AvailabilitySample.observed_at.desc()).limit(2000)).all()
    return [{"observed_at": x.observed_at, "status": x.status, "latency_ms": x.latency_ms, "error": x.error} for x in reversed(samples)]


@router.post("/monitors", status_code=201)
def add_monitor(payload: MonitorInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.host_id:
        owned_host(db, user, payload.host_id)
    url = urlparse(payload.url)
    if url.username or url.password or not url.hostname:
        raise HTTPException(status_code=422, detail="Use a URL without embedded credentials")
    if payload.kind == "http":
        try:
            validate_service_url(payload.url)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    elif url.scheme not in ("tcp", "ssh") or not url.port:
        raise HTTPException(status_code=422, detail="TCP/SSH checks require tcp://host:port or ssh://host:port")
    monitor = AvailabilityMonitor(user_id=user.id, **payload.model_dump())
    db.add(monitor)
    db.commit()
    return {"id": monitor.id, "status": "unknown"}


@router.post("/monitors/{monitor_id}/check")
async def manual_check(monitor_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    monitor = db.get(AvailabilityMonitor, monitor_id)
    if not monitor or monitor.user_id != user.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    await check_monitor(db, monitor)
    return {"status": monitor.status, "last_checked_at": monitor.last_checked_at}


class MonitorSettings(BaseModel):
    is_enabled: bool
    interval_seconds: int = Field(default=60, ge=30, le=86400)


@router.patch("/monitors/{monitor_id}")
def monitor_settings(monitor_id: str, payload: MonitorSettings, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    monitor = db.get(AvailabilityMonitor, monitor_id)
    if not monitor or monitor.user_id != user.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    monitor.is_enabled, monitor.interval_seconds = payload.is_enabled, payload.interval_seconds
    db.commit()
    return {"id": monitor.id, "is_enabled": monitor.is_enabled, "interval_seconds": monitor.interval_seconds}
