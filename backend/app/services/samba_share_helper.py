"""Bounded Samba administration program sent over the configured SSH connection.

Only JSON share specifications are accepted. No arbitrary commands, mount,
format, chmod, guest access, or replacement of existing shares is supported.
This file is standalone so it can run with the host's system Python.
"""
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

MAIN_CONFIG = Path("/etc/samba/smb.conf")
MANAGED_CONFIG = Path("/etc/samba/nexus-shares.conf")
BACKUP_DIRECTORY = Path("/var/backups/nexus-samba")
SYSTEM_MOUNTS = ("/proc", "/sys", "/dev", "/run", "/etc", "/usr", "/var", "/boot")


def run(arguments):
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=20, check=False)
    if result.returncode:
        raise ValueError("Server check failed: " + Path(arguments[0]).name + ": " + result.stderr.strip()[-300:])
    return result.stdout


def flatten_mounts(filesystems):
    result = []
    for filesystem in filesystems:
        target = filesystem.get("target", "")
        if target and target != "/" and not any(target == prefix or target.startswith(prefix + "/") for prefix in SYSTEM_MOUNTS):
            if filesystem.get("fstype") in {"ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "ntfs", "ntfs3", "fuseblk", "exfat", "vfat"}:
                result.append({key: filesystem.get(key) for key in ("target", "source", "fstype")})
        result.extend(flatten_mounts(filesystem.get("children", [])))
    return result


def configuration_hash():
    main = MAIN_CONFIG.read_bytes()
    managed = MANAGED_CONFIG.read_bytes() if MANAGED_CONFIG.exists() else b""
    return hashlib.sha256(main + b"\0" + managed).hexdigest()


def inspect_state():
    parsed = configparser.RawConfigParser(strict=False, interpolation=None)
    parsed.read_string(run(["/usr/bin/testparm", "-s", str(MAIN_CONFIG)]))
    shares = [{"name": name, "path": parsed[name].get("path")} for name in parsed.sections() if name.casefold() != "global"]
    mounts = flatten_mounts(json.loads(run(["/usr/bin/findmnt", "-J", "-o", "TARGET,SOURCE,FSTYPE"]))["filesystems"])
    users = [line.split(":", 1)[0] for line in run(["/usr/bin/pdbedit", "-L"]).splitlines() if ":" in line]
    return {"mounts": mounts, "users": users, "shares": shares, "configuration_hash": configuration_hash()}


def validate_spec(spec, state):
    name = str(spec.get("name", "")).strip()
    username = str(spec.get("username", "")).strip()
    raw_path = str(spec.get("path", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.\-]{0,63}", name) or name.casefold() in {"global", "homes", "printers", "print$"}:
        raise ValueError("Use a share name of 1-64 letters, numbers, spaces, dots, underscores or hyphens")
    if any(share["name"].casefold() == name.casefold() for share in state["shares"]):
        raise ValueError("A share with this name already exists; existing shares are preserved")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.\-]{0,31}", username) or username not in state["users"]:
        raise ValueError("Choose an existing Samba account")
    if not raw_path.startswith("/") or re.search(r"[\x00-\x1f%]", raw_path):
        raise ValueError("Choose an absolute directory path without control characters or Samba substitutions")
    path = Path(raw_path).resolve(strict=True)
    if not path.is_dir():
        raise ValueError("The share path must be an existing directory")
    mounts = [mount for mount in state["mounts"] if path.is_relative_to(Path(mount["target"]).resolve())]
    if not mounts:
        raise ValueError("Choose a directory on an existing mounted storage drive")
    if not isinstance(spec.get("read_only", True), bool):
        raise ValueError("Read-only must be a boolean")
    return {"name": name, "path": str(path), "username": username, "read_only": spec.get("read_only", True)}


def render_share(spec):
    return (f"\n[{spec['name']}]\n    path = {spec['path']}\n    browseable = yes\n"
            f"    guest ok = no\n    valid users = {spec['username']}\n"
            f"    read only = {'yes' if spec['read_only'] else 'no'}\n")


def check_directory_access(spec):
    for permission in ("-r", "-x") + (() if spec["read_only"] else ("-w",)):
        run(["/usr/sbin/runuser", "-u", spec["username"], "--", "/usr/bin/test", permission, spec["path"]])


def atomic_write(path, content, mode=0o644):
    descriptor, temporary = tempfile.mkstemp(prefix=".nexus-", suffix=".conf", dir=path.parent)
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            target.write(content)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def create_share(spec, expected_hash):
    import fcntl
    descriptor = os.open("/run/lock/nexus-samba.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as lock:
        if os.fstat(lock.fileno()).st_uid != 0:
            raise ValueError("Samba administration lock must be owned by root")
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = inspect_state()
        if state["configuration_hash"] != expected_hash:
            raise ValueError("Samba configuration changed; review the share again")
        spec = validate_spec(spec, state)
        check_directory_access(spec)
        if MAIN_CONFIG.is_symlink() or MANAGED_CONFIG.is_symlink():
            raise ValueError("Samba configuration must use regular files")
        main_before = MAIN_CONFIG.read_text(encoding="utf-8")
        managed_existed = MANAGED_CONFIG.exists()
        managed_before = MANAGED_CONFIG.read_text(encoding="utf-8") if managed_existed else ""
        if len(managed_before) > 256_000:
            raise ValueError("Nexus share configuration has reached its size limit")
        managed_after = managed_before + render_share(spec)
        include = f"include = {MANAGED_CONFIG}"
        main_after = main_before if re.search(r"(?im)^\s*include\s*=\s*" + re.escape(str(MANAGED_CONFIG)) + r"\s*$", main_before) else main_before + f"\n# Storage shares managed by Nexus\n[global]\n    {include}\n"
        temporary_paths = []
        try:
            for content in (managed_after, main_after):
                fd, name = tempfile.mkstemp(prefix=".nexus-preview-", suffix=".conf", dir=MAIN_CONFIG.parent)
                with os.fdopen(fd, "w", encoding="utf-8") as target:
                    target.write(content)
                temporary_paths.append(Path(name))
            candidate_main = main_after.replace(str(MANAGED_CONFIG), str(temporary_paths[0]))
            temporary_paths[1].write_text(candidate_main, encoding="utf-8")
            run(["/usr/bin/testparm", "-s", str(temporary_paths[1])])
            BACKUP_DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
            if BACKUP_DIRECTORY.is_symlink() or BACKUP_DIRECTORY.stat().st_uid != 0:
                raise ValueError("Samba backup directory must be owned by root")
            backup = BACKUP_DIRECTORY / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
            backup.mkdir(mode=0o700)
            shutil.copy2(MAIN_CONFIG, backup / "smb.conf")
            if managed_existed:
                shutil.copy2(MANAGED_CONFIG, backup / "nexus-shares.conf")
            try:
                atomic_write(MANAGED_CONFIG, managed_after)
                atomic_write(MAIN_CONFIG, main_after, MAIN_CONFIG.stat().st_mode & 0o777)
                run(["/usr/bin/testparm", "-s", str(MAIN_CONFIG)])
                run(["/usr/bin/smbcontrol", "all", "reload-config"])
                observed = inspect_state()
                if not any(share["name"] == spec["name"] and share["path"] == spec["path"] for share in observed["shares"]):
                    raise ValueError("The resulting Samba configuration did not contain the requested share")
            except Exception:
                atomic_write(MAIN_CONFIG, main_before, MAIN_CONFIG.stat().st_mode & 0o777)
                if managed_existed:
                    atomic_write(MANAGED_CONFIG, managed_before)
                elif MANAGED_CONFIG.exists():
                    MANAGED_CONFIG.unlink()
                run(["/usr/bin/smbcontrol", "all", "reload-config"])
                raise
            return {"verified": True, "configuration_verified": True, "client_access_verified": False, "share": spec, "backup": str(backup)}
        finally:
            for path in temporary_paths:
                path.unlink(missing_ok=True)


def main():
    if os.geteuid() != 0:
        raise ValueError("The SSH account needs sudo permission for Samba administration")
    if len(sys.argv) != 2 or len(sys.argv[1]) > 16000:
        raise ValueError("Invalid share request")
    import base64
    payload = json.loads(base64.b64decode(sys.argv[1], validate=True))
    operation = payload.get("operation")
    if operation == "inspect":
        return inspect_state()
    if operation == "preview":
        state = inspect_state()
        spec = validate_spec(payload, state)
        check_directory_access(spec)
        return {"share": spec, "configuration_hash": state["configuration_hash"]}
    if operation == "create":
        return create_share(payload, payload.get("configuration_hash"))
    raise ValueError("Unsupported Samba operation")


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except Exception as error:
        print(json.dumps({"error": str(error)[:500]}))
        sys.exit(1)
