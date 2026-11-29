import asyncio
import base64
import json
from pathlib import Path
import shlex

from app.core.security import sanitize_log_message
from app.services.homelab_service import credentials
from app.services.ssh_manager import SSHFailure, ssh_manager


async def samba_operation(host, payload):
    secret = credentials(host)
    source = Path(__file__).with_name("samba_share_helper.py").read_text(encoding="utf-8")
    sudo = ["sudo", "-S", "-p", ""] if secret.get("password") else ["sudo", "-n"]
    encoded = base64.b64encode(json.dumps(payload).encode()).decode()
    command = shlex.join([*sudo, "--", "/usr/bin/python3", "-I", "-c", source, encoded])
    code, output, stderr = await asyncio.to_thread(ssh_manager.run, host, secret, command,
        input_text=secret["password"] + "\n" if secret.get("password") else None, timeout=60)
    try:
        result = json.loads(output)
    except ValueError:
        raise SSHFailure("samba_unavailable", sanitize_log_message(stderr, list(secret.values()))[-300:] or "Samba administration requires the SSH account's sudo permission")
    if code or result.get("error"):
        raise SSHFailure("samba_unavailable", sanitize_log_message(result.get("error", "Samba operation failed"), list(secret.values())))
    return result
