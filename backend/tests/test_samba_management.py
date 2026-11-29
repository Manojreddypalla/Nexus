from types import SimpleNamespace
import time
import pytest

from test_nexus import client, test_db, _register_and_auth
from test_epic_homelab import make_host
from app.api import homelab
from app.models.homelab import ManagedHost, ManagementAudit
from app.services import samba_share_helper as helper
from app.services import host_probe
from app.services.ssh_manager import SSHManager, management_command


def test_samba_preview_approval_verification_and_replay_guards(client, test_db, monkeypatch):
    headers = _register_and_auth(client)
    host_id = make_host(client, headers).json()["id"]
    base = f"/api/v1/homelab/hosts/{host_id}/smb"
    assert client.get(base + "/options", headers=headers).status_code == 403
    assert client.patch(f"/api/v1/homelab/hosts/{host_id}", headers=headers, json={"management_enabled": True}).status_code == 200
    spec = {"name": "Storage", "path": "/media/drive", "username": "fixture", "read_only": True}
    operations = []
    async def operation(_host, payload):
        operations.append(payload["operation"])
        if payload["operation"] == "inspect":
            return {"mounts": [], "users": ["fixture"], "shares": [], "configuration_hash": "a" * 64}
        if payload["operation"] == "preview":
            return {"share": spec, "configuration_hash": "a" * 64}
        return {"verified": True, "configuration_verified": True, "client_access_verified": False, "share": spec}
    async def refresh(db, host, force=False):
        host.status = "online"
        host.snapshot_json = {"timestamps": {"smb": "new-observation"}, "smb": {"shares": [{"name": "Storage", "path": "/media/drive"}]}}
        db.commit()
    monkeypatch.setattr(homelab, "samba_operation", operation)
    monkeypatch.setattr(homelab, "refresh_host", refresh)
    assert client.get(base + "/options", headers=headers).status_code == 200
    assert client.post(base + "/preview", headers=headers, json=spec).json()["share"] == spec
    approval = {**spec, "configuration_hash": "a" * 64, "confirmed": False}
    assert client.post(base + "/approve", json={**approval, "confirmed": True}).status_code == 401
    assert client.post(base + "/approve", headers=headers, json=approval).status_code == 400
    approval["confirmed"] = True
    approval["configuration_hash"] = "b" * 64
    assert client.post(base + "/approve", headers=headers, json=approval).status_code == 409
    approval["configuration_hash"] = "a" * 64
    ticket = client.post(base + "/approve", headers=headers, json=approval).json()["approval"]
    execute = {**spec, "configuration_hash": "a" * 64, "approval": ticket}
    assert client.post(base + "/execute", headers=headers, json={**execute, "path": "/media/different"}).status_code == 403
    response = client.post(base + "/execute", headers=headers, json=execute)
    assert response.status_code == 200
    assert response.json()["verified"] is True
    assert response.json()["client_access_verified"] is False
    assert client.post(base + "/execute", headers=headers, json=execute).status_code == 403
    assert operations.count("create") == 1
    factory, _, _ = test_db
    with factory() as db:
        audit = db.query(ManagementAudit).filter_by(action="smb:create").one()
        assert audit.result_json["configuration_verified"] is True


@pytest.mark.parametrize("changes", [
    {"name": "global"}, {"name": "share\ninclude = /evil"},
    {"username": "root; reboot"}, {"path": "/media/%u"},
    {"path": "/media/drive\npreexec = evil"},
])
def test_samba_helper_rejects_configuration_injection(changes):
    state = {"shares": [], "users": ["fixture"], "mounts": []}
    with pytest.raises(ValueError):
        helper.validate_spec({"name": "Storage", "path": "/media/drive", "username": "fixture", "read_only": True, **changes}, state)


def test_samba_helper_rejects_replacing_existing_share():
    state = {"shares": [{"name": "STORAGE"}], "users": ["fixture"], "mounts": []}
    with pytest.raises(ValueError, match="already exists"):
        helper.validate_spec({"name": "Storage", "path": "/media/drive", "username": "fixture"}, state)


def test_samba_mount_inventory_excludes_system_and_root_filesystems():
    filesystems = [{"target": "/", "fstype": "ext4", "children": [
        {"target": "/media/drive", "source": "/dev/sdb1", "fstype": "exfat"},
        {"target": "/var/lib/containers", "fstype": "ext4"},
        {"target": "/proc", "fstype": "proc"},
    ]}]
    assert helper.flatten_mounts(filesystems) == [{"target": "/media/drive", "source": "/dev/sdb1", "fstype": "exfat"}]


def test_active_ssh_stream_survives_pool_age_limit():
    manager = SSHManager()
    transport = SimpleNamespace(is_active=lambda: True)
    connection = SimpleNamespace(get_transport=lambda: transport)
    manager.pool["host"] = (connection, "lock", time.monotonic() - 1000)
    release = manager.reserve_stream("host")
    assert manager.connect(SimpleNamespace(id="host"), {}) == (connection, "lock")
    release()


def test_service_commands_take_sudo_password_via_stdin_only():
    command = management_command("service", "smbd.service", "restart", ["smbd.service"])
    assert command == "sudo -S -p '' -- systemctl restart smbd.service"


def test_smart_command_json_error_is_not_reported_as_available(monkeypatch):
    def command(arguments, json_output=False):
        if arguments[0] == "lsblk":
            return {"blockdevices": [{"name": "sda", "type": "disk"}]}
        return {"smartctl": {"exit_status": 2, "messages": [{"string": "Permission denied"}]}}
    monkeypatch.setattr(host_probe, "command", command)
    disk = host_probe.health()["disks"][0]
    assert disk["availability"] == "unavailable"
    assert disk["smart_status"] is None
    assert disk["reason"]
