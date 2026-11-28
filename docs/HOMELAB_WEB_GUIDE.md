# Home Server web guide

Open **Home Server → Overview** at `/homelab/overview`. The desktop sidebar is collapsible. On narrow browsers, the **Home Server page** selector reaches every view and preserves the selected host.

Codex owns the web frontend and backend; Antigravity owns Android/native UX. Both clients use the same API. SSH and Legendary run only on the backend.

## Pages

| Page | Route | Purpose |
| --- | --- | --- |
| Overview | `/homelab/overview` | CPU, RAM/swap, uptime, temperature where reported, Docker counts, hardware history, storage and availability |
| Servers | `/homelab/servers` | Multiple hosts, connection state, add/edit/settings, availability checks and saved shortcuts |
| Docker Containers | `/homelab/containers` | Search/filter workloads; inspection, resources, ports, mounts, networks, health, logs and confirmed controls; images/volumes/networks tabs |
| Compose Stacks | `/homelab/compose` | Existing project membership and confirmed start/stop/restart of member containers |
| System Services | `/homelab/services` | Search/filter systemd units, logs, allowlist state and permitted controls |
| Storage | `/homelab/storage` | Mounted filesystems, capacity/free space, devices and available SMART/temperature |
| Network | `/homelab/network` | Interfaces, addresses, counters/rates, Tailscale state and traffic history |
| SMB Shares | `/homelab/smb` | Share paths/accessibility, Samba status/logs, reported sessions and allowlisted restart |
| SSH Connections | `/homelab/ssh` | Trusted connection configuration and optional terminal |
| Logs | `/homelab/logs` | Bounded recent container/service logs and authenticated live output |
| Monitoring History | `/homelab/history` | Category/range selection, charts, dated observations and sample inspection |

In a browser, `/system/servers` redirects to Overview. Saved provider health checks/custom shortcuts remain linked from Servers at `/system/servers/shortcuts`. Android retains its own server-management UI.

## Add or edit a server

1. Choose **Add server**. Enter its name, hostname/IP, SSH port and username.
2. Choose password or private-key authentication. A key can include a passphrase. For an existing connection, blank credential fields preserve the stored credentials.
3. Choose **Discover host fingerprint**. This obtains a public key; it does not prove that the host is trusted.
4. Compare the SHA256 fingerprint with a trusted SSH client or the server console. Confirm verification before saving. Changing address/port clears the confirmation.
5. Save, then choose **Test / discover** or **Refresh discovery**. Discovery is queued; a queued response is not an immediate claim that the host is online.

Credentials are encrypted on the backend, excluded from responses and never saved in browser preferences. New connections start with management/terminal disabled. Prefer a dedicated SSH key for permanent monitoring.

**Disconnect** disables monitoring and closes its reused SSH transport; it does not stop the host or any service. **Reconnect** re-enables monitoring.

## Interpret status honestly

- Online reflects a successful observation. Check its last-success and category timestamps.
- Authentication failure, host-key mismatch and unavailable credentials are distinct from reachability.
- Unreachable/lost connection does not prove the server is powered off. Cached observations retain their original timestamps.
- Missing measurements remain Unavailable, rather than measured zero. A missing Docker health check differs from an unhealthy container.
- SMART, temperature and SMB sessions depend on tools/permissions. Missing session data does not prove zero clients.
- Traffic rates need two actual counter observations. Virtual interfaces can duplicate traffic; the Network table exposes individual interfaces.
- Availability percentages describe retained observations, not unobserved time. TCP/SSH checks measure reachability; HTTP 401/403 can indicate an available authenticated application.

## Monitoring settings

Open the selected server’s gear button. Saving configuration or administrative access requires a fresh **Nexus account password**.

| Category | Default/minimum collection interval |
| --- | --- |
| Hardware, Docker, network | 30 seconds |
| Services and SMB | 60 seconds |
| Storage | 5 minutes |
| Hardware health | 15 minutes |
| Application availability | 60 seconds by default; configurable per check |

Disable individual categories, adjust allowed intervals and choose host retention (1–90 days; default 14). Availability keeps 30 days. Local alerts can cover reachability, unhealthy containers, temperature and low storage; they send no external messages and perform no automatic recovery.

The web view polls snapshots every 30 seconds and history/availability every 60 seconds while active. Backend collection is independent of browser sessions. History queries return at most 2,000 samples; charts preserve missing-data gaps. Observation tables reveal older rows progressively and format sample JSON only when expanded.

## Confirmed operations

Replace previously shared weak SSH credentials or configure a dedicated key before enabling administration. Nexus does not install sudo rules or grant unrestricted privileges.

1. Enable management explicitly in server settings.
2. For systemd, add the exact unit name to the allowlist and provision narrow permissions separately.
3. Select an action and review the host/resource. Compose confirmation lists the affected existing containers.
4. Confirm and enter a fresh **Nexus password**, not the SSH password.
5. The backend creates a one-use approval, executes fixed commands and observes the resulting state.

Success requires verified resulting state. Denied/unverified outcomes remain visible and are audited. Passwords clear after attempts. Requests have bounded, longer timeouts and are never automatically retried. If connectivity fails, inspect audit/state before retrying: a timeout does not prove the command did not run.

Critical connectivity system services are protected. Compose operations control existing member containers rather than arbitrary YAML. There are no delete/prune/volume-removal, filesystem-permission or Samba-configuration controls. No live disruptive operation was used during verification.

## Logs and optional terminal

Logs load the last 200 lines or stream through authenticated fetch. Streams stop after two minutes; reconnect deliberately. The browser retains at most 64,000 characters. Nonzero exit codes and permission failures remain visible. Tokens use headers, never query strings.

The terminal is separately disabled by default and requires fresh Nexus-password authentication. It uses only configured hosts, authenticates in the first WebSocket frame and enforces a five-minute input-idle timeout. The web UI is line-oriented with disconnect/Ctrl+C, not a full terminal emulator. Full-screen applications may require a local SSH client. Live administrative terminal use has not been verified on the real host.

## Verification environment

The HP T630 Overview was checked against live telemetry. Browser tests of reauthentication, verified simulated operations/audit, logs/SSE, fingerprint gating, empty states and narrow layouts used a disposable database with fake SSH. They never sent management commands to the real server.

After a web production build, run `python tests/homelab_browser_server.py --port 8770` from backend for an isolated empty test instance. Its disposable credentials are in that script’s docstring. An optional private recorded snapshot can be supplied with `--snapshot`; never commit snapshots or expose the test server. The harness is not registered by normal application startup.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No hosts | Confirm the Nexus account/server URL, then add a real SSH connection |
| Host-key mismatch | Investigate and verify the new key out of band; do not bypass validation |
| Credentials unavailable | Restore the matching NEXUS_CREDENTIAL_KEY for this database |
| One category unavailable | Check its toggle, host tools and the SSH account’s read permissions |
| Management denied / 403 | Check enablement, allowlist, protected units and the fresh Nexus password |
| Attempt unverified / 502 | Inspect audit and a fresh snapshot before retrying |
| Empty/denied logs | Inspect exit code/permissions; empty text is not proof of successful access |
| Proxy breaks live logs/terminal | Use the shipped unbuffered SSE/WebSocket configuration and correct private URL |
| Phone cannot reach localhost | Use the Nexus machine’s reachable LAN/Tailscale URL; localhost is the phone |
| Stale/shifted history | Check timestamps, retention and server clock; stored UTC values are interpreted consistently |

See [the API contract](../API_CONTRACT.md) for exact requests, [deployment](../DEPLOYMENT.md) for database/key migration and [the verification report](EPIC_HOMELAB_REPORT.md) for dated results and measurements.
