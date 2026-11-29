"""Read-only Linux collector sent over SSH. Uses stdlib; never installs host software.

stdout is a sanitized JSON snapshot. Docker environment variables, secrets and
full inspect objects are intentionally never included in the returned data.
"""
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time


def command(args, json_output=False):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=8)
        if r.returncode and json_output:
            try:
                return json.loads(r.stdout[:2_000_000])
            except ValueError:
                pass
        if r.returncode:
            return {"unavailable": True, "reason": "Permission denied, command unavailable, or command failed", "exit_code": r.returncode}
        text = r.stdout[:2_000_000]
        return json.loads(text) if json_output else text.strip()
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {"unavailable": True, "reason": "Not supported, permission denied, or timed out"}


def lines(args):
    data = command(args)
    if isinstance(data, dict):
        return data
    return [json.loads(x) for x in data.splitlines() if x.strip()]


def hardware():
    mem = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":", 1)
        mem[k] = int(v.strip().split()[0]) * 1024
    def cpu():
        v = list(map(int, open("/proc/stat").readline().split()[1:]))
        return sum(v[:8]), v[3] + v[4]
    first = cpu()
    time.sleep(0.25)
    last = cpu()
    delta = last[0] - first[0]
    temps = []
    for path in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            value = int(open(path).read()) / 1000
            if -20 < value < 150:
                temps.append(value)
        except (ValueError, OSError):
            pass
    cpuinfo = open("/proc/cpuinfo").read()
    model = re.search(r"model name\s*:\s*(.+)", cpuinfo)
    return {"hostname": platform.node(), "os": dict(x.rstrip().split("=", 1) for x in open("/etc/os-release") if "=" in x).get("PRETTY_NAME", "Linux").strip('"'),
        "architecture": platform.machine(), "cpu_model": model.group(1) if model else None, "cpu_count": os.cpu_count(),
        "cpu_percent": round(100 * (1 - (last[1] - first[1]) / delta), 1) if delta else None,
        "memory_total_bytes": mem.get("MemTotal"), "memory_available_bytes": mem.get("MemAvailable"),
        "memory_used_bytes": mem.get("MemTotal", 0) - mem.get("MemAvailable", 0),
        "swap_total_bytes": mem.get("SwapTotal"), "swap_used_bytes": mem.get("SwapTotal", 0) - mem.get("SwapFree", 0),
        "uptime_seconds": int(float(open("/proc/uptime").read().split()[0])), "load": os.getloadavg(),
        "temperature_c": max(temps) if temps else None}


def docker():
    rows = lines(["docker", "ps", "-a", "--no-trunc", "--format", "{{json .}}"])
    if isinstance(rows, dict):
        return rows
    stats = lines(["docker", "stats", "--no-stream", "--format", "{{json .}}"])
    stat_map = {r["Name"]: r for r in stats} if isinstance(stats, list) else {}
    result = []
    # Project only safe fields at the CLI boundary, including health status only.
    fmt = '{"id":{{json .Id}},"started_at":{{json .State.StartedAt}},"restart_count":{{.RestartCount}},"mounts":{{json .Mounts}},"networks":{{json .NetworkSettings.Networks}},"project":{{json (index .Config.Labels "com.docker.compose.project")}},"health":{{with index .State "Health"}}{{json .Status}}{{else}}null{{end}}}'
    inspect = lines(["docker", "inspect", "--format", fmt] + [r["ID"] for r in rows]) if rows else []
    details = {r["id"]: r for r in inspect} if isinstance(inspect, list) else {}
    for row in rows:
        detail = details.get(row["ID"], {})
        # Network objects can contain labels; expose names and IPs only.
        networks = [{"name": name, "ip": v.get("IPAddress")} for name, v in (detail.get("networks") or {}).items()]
        result.append({"id": row["ID"], "name": row["Names"], "image": row["Image"], "state": row["State"],
            "status": row["Status"], "health": detail.get("health"), "ports": row.get("Ports"),
            "started_at": detail.get("started_at"), "restart_count": detail.get("restart_count"),
            "mounts": [{k: m.get(k) for k in ("Type", "Source", "Destination", "RW")} for m in (detail.get("mounts") or [])],
            "networks": networks, "compose_project": detail.get("project"),
            "stats": {k: stat_map.get(row["Names"], {}).get(k) for k in ("CPUPerc", "MemUsage", "MemPerc", "NetIO", "BlockIO")}})
    return {"containers": result, "inspection": inspect if isinstance(inspect, dict) else {"available": True}, "compose": command(["docker", "compose", "ls", "-a", "--format", "json"], True),
        "images": lines(["docker", "image", "ls", "--format", "{{json .}}"]),
        "volumes": lines(["docker", "volume", "ls", "--format", "{{json .}}"]),
        "networks": lines(["docker", "network", "ls", "--format", "{{json .}}"])}


def storage():
    mounts = []
    data = command(["findmnt", "--json", "-o", "SOURCE,TARGET,FSTYPE"], True)
    def visit(rows):
        for r in rows:
            path = r.get("target")
            if path and r.get("fstype") not in ("squashfs", "proc", "sysfs", "tmpfs", "devtmpfs", "overlay", "cgroup2"):
                try:
                    size = shutil.disk_usage(path)
                    mounts.append({**{k: r.get(k) for k in ("source", "target", "fstype")}, "total_bytes": size.total, "used_bytes": size.used, "free_bytes": size.free})
                except OSError:
                    mounts.append({"target": path, "unavailable": True})
            visit(r.get("children", []))
    if isinstance(data, dict):
        visit(data.get("filesystems", []))
    return {"mounts": mounts, "devices": command(["lsblk", "-J", "-b", "-o", "NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL"], True)}


def services():
    data = command(["systemctl", "list-units", "--type=service", "--all", "--no-pager", "--plain", "--no-legend"])
    if not isinstance(data, str):
        return data
    result = []
    for line in data.splitlines():
        parts = line.strip().lstrip("● ").split(None, 4)
        if len(parts) == 5:
            result.append(dict(zip(("name", "load", "active", "state", "description"), parts)))
    return {"services": result}


def network():
    tailscale = command(["tailscale", "status", "--json"], True)
    if isinstance(tailscale, dict) and not tailscale.get("unavailable"):
        tailscale = {"state": tailscale.get("BackendState"), "ips": tailscale.get("TailscaleIPs"), "peers": len(tailscale.get("Peer", {}))}
    counters = {}
    for row in open("/proc/net/dev").readlines()[2:]:
        name, values = row.split(":", 1)
        nums = values.split()
        counters[name.strip()] = {"rx_bytes": int(nums[0]), "tx_bytes": int(nums[8])}
    return {"interfaces": command(["ip", "-j", "address", "show"], True), "counters": counters, "tailscale": tailscale}


def smb():
    data = command(["testparm", "-s", "--suppress-prompt"])
    shares, current = [], None
    if isinstance(data, str):
        for line in data.splitlines():
            match = re.match(r"\[([^]]+)\]", line.strip())
            if match:
                current = {"name": match.group(1)}
                if current["name"] != "global":
                    shares.append(current)
            elif current and "=" in line:
                k, v = (x.strip() for x in line.split("=", 1))
                if k in ("path", "read only", "browseable"):
                    current[k] = v
        for share in shares:
            share["accessible"] = os.path.isdir(share.get("path", ""))
    sessions = command(["smbstatus", "--json"], True)
    return {"shares": shares, "discovery": "available" if isinstance(data, str) else data,
            "sessions": {k: sessions.get(k) for k in ("sessions", "tcons", "open_files") if k in sessions} if isinstance(sessions, dict) and not sessions.get("unavailable") else sessions,
            "sessions_note": "Sessions may require elevated read permissions; missing data is unknown."}


def health():
    disks = command(["lsblk", "-J", "-d", "-o", "NAME,TYPE"], True)
    result = []
    for disk in disks.get("blockdevices", []) if isinstance(disks, dict) else []:
        if disk.get("type") == "disk":
            data = command(["smartctl", "-j", "-H", "-A", "/dev/" + disk["name"]], True)
            smart = data.get("smart_status") if isinstance(data, dict) else None
            temperature = data.get("temperature") if isinstance(data, dict) else None
            reported = isinstance(smart, dict) or isinstance(temperature, dict)
            result.append({"device": disk["name"], "smart_status": smart, "temperature": temperature,
                           "availability": "available" if reported else "unavailable",
                           "reason": None if reported else (data.get("reason") if isinstance(data, dict) else None) or "SMART data was not returned; check device support and read permissions"})
    return {"disks": result}


def main():
    started, cpu_started = time.monotonic(), time.process_time()
    requested = json.loads(sys.stdin.readline())
    available = {"hardware": hardware, "docker": docker, "storage": storage, "services": services, "network": network, "smb": smb, "health": health}
    result = {}
    for category in requested:
        if category in available:
            try:
                result[category] = available[category]()
            except Exception:
                result[category] = {"unavailable": True, "reason": "Collector could not read this category"}
    import resource
    result["_collector_metrics"] = {"elapsed_seconds": round(time.monotonic() - started, 3),
        "self_cpu_seconds": round(time.process_time() - cpu_started, 3),
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
