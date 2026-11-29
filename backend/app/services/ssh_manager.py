"""Pinned SSH connections with bounded reuse and fixed management commands."""
import base64
import hashlib
import io
import json
import re
import shlex
import socket
import threading
import time
from pathlib import Path

import paramiko


class SSHFailure(ValueError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def fingerprint(key):
    return "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")


def probe_key(host, port):
    transport = None
    try:
        transport = paramiko.Transport(socket.create_connection((host, port), timeout=8))
        transport.start_client(timeout=8)
        key = transport.get_remote_server_key()
        return {"fingerprint": fingerprint(key), "key_type": key.get_name()}
    finally:
        if transport:
            transport.close()


class PinnedKey(paramiko.MissingHostKeyPolicy):
    def __init__(self, expected):
        self.expected = expected

    def missing_host_key(self, client, hostname, key):
        if fingerprint(key) != self.expected:
            raise SSHFailure("host_key_mismatch", "SSH host key changed or does not match the trusted fingerprint")


class SSHManager:
    def __init__(self):
        self.pool = {}
        self.guard = threading.RLock()
        self.stream_counts = {}

    def reserve_stream(self, host_id):
        with self.guard:
            if sum(self.stream_counts.values()) >= 4 or self.stream_counts.get(host_id, 0) >= 2:
                raise SSHFailure("busy", "SSH streaming limit reached; close an existing terminal or live log")
            self.stream_counts[host_id] = self.stream_counts.get(host_id, 0) + 1
        def release():
            with self.guard:
                remaining = self.stream_counts.get(host_id, 1) - 1
                if remaining:
                    self.stream_counts[host_id] = remaining
                else:
                    self.stream_counts.pop(host_id, None)
        return release

    def disconnect(self, host_id):
        with self.guard:
            cached = self.pool.pop(host_id, None)
            if cached:
                cached[0].close()

    def connect(self, host, credentials):
        with self.guard:
            cached = self.pool.get(host.id)
            if cached and (time.monotonic() - cached[2] < 120 or self.stream_counts.get(host.id, 0)) and cached[0].get_transport() and cached[0].get_transport().is_active():
                return cached[0], cached[1]
            self.disconnect(host.id)
            while len(self.pool) >= 4:
                idle_host = next((host_id for host_id in self.pool if not self.stream_counts.get(host_id, 0)), None)
                if idle_host is None:
                    raise SSHFailure("busy", "SSH connection limit reached; close an existing terminal or live log")
                self.disconnect(idle_host)
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(PinnedKey(host.host_key_fingerprint))
            key = None
            if credentials.get("private_key"):
                for cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
                    try:
                        key = cls.from_private_key(io.StringIO(credentials["private_key"]), password=credentials.get("passphrase"))
                        break
                    except (paramiko.SSHException, ValueError):
                        continue
                if not key:
                    raise SSHFailure("authentication_failed", "The SSH private key could not be loaded")
            try:
                client.connect(host.hostname, port=host.port, username=host.username,
                    password=credentials.get("password"), pkey=key, allow_agent=False, look_for_keys=False,
                    timeout=8, auth_timeout=10, banner_timeout=10)
            except paramiko.AuthenticationException:
                client.close()
                raise SSHFailure("authentication_failed", "SSH authentication failed; verify the configured credentials")
            except SSHFailure:
                client.close()
                raise
            except (socket.timeout, OSError, paramiko.SSHException):
                client.close()
                raise SSHFailure("unreachable", "SSH could not be reached or its handshake failed; this does not prove the server is powered off")
            lock = threading.RLock()
            self.pool[host.id] = (client, lock, time.monotonic())
            return client, lock

    def run(self, host, credentials, command, input_text=None, timeout=45):
        client, lock = self.connect(host, credentials)
        with lock:
            channel = None
            try:
                stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
                channel = stdout.channel
                if input_text:
                    stdin.write(input_text)
                    stdin.flush()
                stdin.channel.shutdown_write()
                # Drain both streams together: a full stderr window must never
                # deadlock stdout collection or recv_exit_status.
                text, error = bytearray(), bytearray()
                deadline = time.monotonic() + timeout
                while True:
                    if channel.recv_ready():
                        text.extend(channel.recv(32768))
                    if channel.recv_stderr_ready():
                        error.extend(channel.recv_stderr(8192))
                    if len(text) > 2_000_000 or len(error) > 64_000:
                        raise SSHFailure("response_too_large", "SSH response exceeded the configured limit")
                    if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():
                        break
                    if time.monotonic() >= deadline:
                        raise socket.timeout()
                    time.sleep(0.01)
                return channel.recv_exit_status(), text.decode("utf-8", errors="replace"), error.decode("utf-8", errors="replace")
            except (socket.timeout, OSError, paramiko.SSHException):
                self.disconnect(host.id)
                raise SSHFailure("connection_lost", "SSH connection was interrupted or timed out; monitoring will retry")
            finally:
                if channel:
                    channel.close()

    def discover(self, host, credentials, categories):
        source = Path(__file__).with_name("host_probe.py").read_text(encoding="utf-8")
        code, data, _ = self.run(host, credentials, "timeout 45s python3 -c " + shlex.quote(source), json.dumps(categories) + "\n", timeout=50)
        if code:
            raise SSHFailure("discovery_failed", "Read-only discovery failed; the server needs Python 3 and permission to read the requested resources")
        try:
            return json.loads(data)
        except ValueError:
            raise SSHFailure("discovery_failed", "Server returned invalid discovery data")


ssh_manager = SSHManager()


def management_command(kind, target, action, allowed_services):
    if kind == "container":
        if action not in ("start", "stop", "restart", "pause", "unpause") or not re.fullmatch(r"[a-f0-9]{12,64}", target):
            raise ValueError("Invalid container action or ID")
        return shlex.join(["docker", action, target])
    if kind == "service":
        if target not in allowed_services or not re.fullmatch(r"[A-Za-z0-9_.@-]+\.service", target):
            raise ValueError("Service is not explicitly allowlisted")
        if action not in ("start", "stop", "restart"):
            raise ValueError("Unsupported service action")
        if target in ("ssh.service", "sshd.service", "docker.service", "tailscaled.service", "NetworkManager.service", "systemd-networkd.service"):
            raise ValueError("Critical connectivity service is protected from remote management")
        return shlex.join(["sudo", "-S", "-p", "", "--", "systemctl", action, target])
    raise ValueError("Unsupported management resource")
