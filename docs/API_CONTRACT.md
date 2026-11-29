# Nexus shared backend API contract

Status: the library and HomeLab repairs are deployed on the HP T630 as repair-b4fc605 with migration 006. The website and Android source share the contract below. See HANDOFF.md for current deployment and verification details.
The website and native Android implementation are integrated into the main branch and use this shared backend contract.

## Compatibility and transport

The live LAN base URL is `http://192.168.1.96:8088`. Both `/api/v1/*` and the exact `/health` endpoint are proxied to the backend. `/health` returns `{"status":"ok","service":"nexus-backend","version":"0.1.0"}`, including through Nginx; Android server setup uses it. No API shapes changed during migration. Production JWT rotation requires a new Nexus login while the preserved independent credential key keeps provider/SSH secrets readable. LAN HTTP requires Android's Trusted LAN HTTP Mode.

All REST paths below are relative to `/api/v1`. Send `Authorization: Bearer <Nexus access token>`; existing auth APIs remain unchanged. JSON errors use FastAPI `detail`. Missing measurements are `null` or explicitly unavailable, never measured zero. Date strings are ISO 8601; durations are integer seconds; resource sizes are bytes. Android calls the same backend; it must not run Legendary or connect to SSH independently.

Existing Steam, Jellyfin, Komga, library, activity and analytics endpoints remain available. New response fields are additive. Use the configured Nexus URL for relative media URLs. Fetch SSE with an Authorization header; do not put tokens in query strings.

## Epic authentication and connection

- `POST /providers/epic/auth/start`, body `{ "connection_id": null }` (or an existing Epic connection ID for reauthentication). Returns `{ "attempt": "one-use opaque value", "url": "https://www.epicgames.com/...", "expires_in_seconds": 600 }`.
- Open the returned Epic URL externally. Epic handles credentials and 2FA. The user pastes its authorization code/JSON into Nexus. Nexus never asks for an Epic password.
- `POST /providers/epic/auth/complete`, body `{ "attempt": "...", "code": "authorization code, Epic JSON, or returned code URL" }`. Returns `{ "id": "provider connection ID", "account": { "id": "Epic account ID", "display_name": "..." }, "authentication_status": "connected" }`. Attempts expire and are single-use. Tokens are encrypted server-side and never returned. Reauthentication must match the connected Epic account.
- `POST /providers/epic/{id}/sync` returns `{ "status": "queued" }` immediately. Poll status; do not keep a mobile HTTP request open for synchronization.
- `GET /providers/epic/{id}/status` returns account, authentication_status, imported_games (distinct canonical games), owned_app_records (Epic app/edition records), games_with_playtime, nullable imported_playtime_seconds, last_sync_at, next_sync_at, job, sync_details and a capability map with supported/conditional/unavailable explanations.
- Epic preference PATCH accepts `config_json: {"fetch_achievements": true, "fetch_cloud_metadata": false}` (either key optional). Account identity and diagnostic fields are server-managed; full config replacement is rejected. Catalog metadata caches for seven days; achievement responses cache independently for 24 hours.
- Existing `POST /providers/{id}/test`, `PATCH /providers/{id}` and `POST /providers/{id}/disconnect` apply. PATCH accepts is_paused and sync_interval_minutes (default Epic 360). Disconnect clears local Epic tokens but retains imported games and provider ownership.
- `GET /providers/{id}/jobs` exposes persisted jobs. Sync overlap is rejected or an already-running job is retained; failures preserve games.

`GET /library?media_type=game&source=epic` includes canonical games with Epic ownership even when the primary source is Steam. Summaries add `sources: string[]`. The game object adds `provider_playtime: [{provider, seconds: number|null, last_played_at: string|null}]`, `playtime_available: boolean`, and `imported_playtime_policy`. Each provider aggregate is preserved. Combined imported baseline uses the largest aggregate rather than summing potentially overlapping lifetime data. Effective playtime then applies existing manual sessions, adjustments and display overrides. Imported lifetime aggregates create no fictional dated sessions.

Legendary JSON fallback remains at `/system/import/epic/preview` and `/system/import/epic/confirm`.

## Homelab SSH configuration (administrator only)

- `POST /homelab/host-key`, body `{ "hostname": "host or IP", "port": 22 }` returns fingerprint and key_type without authentication to the remote host. This is discovery, not proof of trust: require the user to verify the fingerprint before saving.
- `POST /homelab/hosts`, body `{ "name": "Home server", "hostname": "...", "port": 22, "username": "...", "host_key_fingerprint": "SHA256:...", "password": "..." }`; alternatively private_key and optional passphrase. Password/key inputs must be masked and never stored in frontend preferences/logs. Returns a public host record; secrets never appear in responses.
- `PUT /homelab/hosts/{id}/connection`: same shape; omitted password/key preserves existing encrypted credentials. Key/password replacement invalidates the reused SSH connection.
- `GET /homelab/hosts`: public configurations and connection status. Read-only monitoring is the default. `management_enabled` and `terminal_enabled` both default false.
- `PATCH /homelab/hosts/{id}`: is_enabled; management_enabled/terminal_enabled/config_json additionally require current_password (the **Nexus** password). Configuration supports intervals, features, retention_days (1–90), allowed_services and local-alert thresholds. No sudo privileges are installed automatically.
- `POST /homelab/hosts/{id}/discover` queues a real read-only discovery; `POST /homelab/hosts/{id}/disconnect` disables monitoring and closes the cached connection. Re-enable via PATCH then discover.
- `GET /homelab/hosts/{id}/snapshot`: `{ host, data }`, with hardware, docker, services, storage, network, smb, health and per-category timestamps. Values reflect actual discovery; individual categories can return `{ unavailable: true, reason: ... }`. Prior cached data remains timestamped if connectivity fails.
- Host status distinguishes online, unknown, authentication_failed, host_key_mismatch, credentials_unavailable, unreachable, connection_lost, and discovery_failed. Unreachable does not assert the host is powered off.
- `GET /homelab/hosts/{id}/history?category=hardware&hours=24`: bounded dated samples `{observed_at,data}`. Default retention 14 days, at most 2,000 returned samples. Unknown gaps are not zeroes.

Defaults in seconds: hardware/docker/network 30, system services/SMB 60, storage 300, hardware health 900; application availability 60. Intervals cannot be reduced below these bounds. Collection is bounded to two hosts at once, with pinned SSH reuse, timeouts and backoff. No Docker socket is mounted in Nexus.

## Confirmed management actions

All action requests are authenticated, host-scoped and disabled until management is explicitly enabled. Before disruption, show the exact host, resource and action and require confirmation using the signed-in owner session. No repeated Nexus password is required.

1. `POST /homelab/hosts/{id}/actions/approve`, body `{ "kind": "container|compose|service", "target": "discovered ID/project/service", "action": "start|stop|restart|pause|unpause", "confirmed": true }`. Returns one-use approval, expiry (90s), and operation_count. Service actions require allowed_services; critical SSH/Docker/Tailscale/network services are protected. Compose start/stop/restart controls existing project containers, without parsing or executing Compose YAML.
2. `POST /homelab/hosts/{id}/actions/execute`, same kind/target/action plus approval. Approval is tied to the exact command set and cannot be replayed. Response includes `verified`, command exit codes and observed resulting state. Only show success when verified is true.
3. `GET /homelab/hosts/{id}/audit`: recent management results. No destructive delete/prune/volume-removal APIs exist.

`GET /homelab/hosts/{id}/logs?kind=container|service&target=...` returns bounded text and exit_code. `/logs/stream` with the same query is authenticated SSE, maximum 120 seconds; reconnect deliberately. Permissions denied must be shown as unavailable, not empty logs.

Optional terminal: WebSocket `/api/v1/homelab/hosts/{id}/terminal`. First JSON frame `{ "token": "Nexus bearer token" }`. The server must be explicitly configured and terminal-enabled. Subsequent text frames carry input; server text frames carry output. Five-minute input idle timeout. Never send tokens/passwords in the URL. Terminal access is audited separately and does not expand ordinary management commands.

## Availability monitoring

Pausing a monitor only suspends scheduled availability checks. It does not stop, pause, disable or block the application. Use container or system-service actions for lifecycle control. The UI labels this state "Monitoring paused" and retains the last observation timestamp.


`GET /homelab/monitors` returns configured checks, status, last_checked_at, latency_ms, nullable availability_percent and observed outage transitions. Availability is the percentage of actual observations, not a claim about unobserved time.
`POST /homelab/monitors` body `{ "name": "...", "url": "http(s)://host:port or tcp://host:port or ssh://host:port", "kind": "http|tcp|ssh", "interval_seconds": 60, "host_id": null }`. TCP/SSH port checks measure reachability, not authentication or full application health. Embedded URL credentials are rejected.

## Database and rollout

Additive migrations: 004_epic_integration (provider ownership, auth attempts, sync leases) and 005_homelab (hosts, samples, monitors, approvals and audit). Preserve PostgreSQL and storage volumes. Carry the matching NEXUS_CREDENTIAL_KEY when moving the database; changing it without re-encryption makes saved provider/SSH credentials unreadable. With an independent credential key configured, rotating NEXUS_SECRET_KEY invalidates Nexus login sessions without changing credential encryption.

Integration gate: backend tests, frontend build, Docker build and Android branch verification must be recorded before final merge. No Android worktree files are owned or edited by this backend task.


## Android compatibility notes

- `GET /homelab/hosts` also includes the proposed flattened `snapshot` projection (`ram_used_bytes`, `ram_total_bytes`, CPU, uptime, disks, containers, compose_stacks, services, smb_shares). Rich per-category data remains in `GET /snapshot`.
- `POST /homelab/hosts/{id}/refresh` is an alias for `/discover`.
- `POST /homelab/monitors/{id}/check` performs a real check; PATCH on the same resource updates is_enabled and interval_seconds.
- Logs include both text and lines. Use the generic authenticated `/logs?kind=...&target=...` route. Container-specific compatibility action paths are documented below and retain the same owner-session/approval checks.
- There is no demo-login endpoint in this production-oriented backend. Watch routes are `/watch/all-media`, `/watch/continue-watching`, `/watch/next-up`, `/watch/now-watching`, `/watch/recently-watched`, `/watch/recently-added`; Calendar is `/calendar`. See backend OpenAPI for the authoritative existing route list.


## Latest additive compatibility routes

The Android draft's `/hosts/{id}/containers/{container_id}/action` and `/hosts/{id}/services/{unit}/action` are now implemented as wrappers around the same one-use approval engine. Request body must include `action` and `confirmed: true`. The signed-in owner session authorizes the request; no repeated password is required. Missing authentication returns 401. Optional `current_password` is accepted for older clients and ignored. A 200 response guarantees `ok: true` and `verified: true`; failures to observe the expected state return 502. `/hosts/{id}/containers/{container_id}/logs?tail=100` is also available and returns both `lines` and `text`.

The flattened `snapshot.services` compatibility list uses `unit` and boolean `active`, plus `active_state` for the full systemd state. The rich snapshot retains the original state strings. Host snapshots retain per-category timestamps. Do not convert null CPU/temperature or unknown connection states into zero/offline in Android.

`GET /homelab/alerts` returns opt-in local alerts from actual observed host reachability, container health, high temperature and low storage. It sends no external notifications and performs no recovery actions. Defaults: alerts disabled, temperature 80 C, storage free threshold 5 percent. Monitor PATCH permits enabling/disabling an individual availability check. Unknown Epic playtime is excluded from the unplayed-game count and is returned as `gaming.unknown_playtime_games` in analytics.

## Final response and monitoring details

Epic status counts canonical games separately from app/edition records. For each canonical game, the status playtime aggregate uses the maximum known Epic app aggregate; unknown values stay null. Actual `acquisitionDate` values are stored as `acquired_at`. These are account acquisition timestamps, not payment receipts or proof that a game was purchased instead of claimed free. Catalog publisher attributes are used when explicitly returned. Store creation/date-added timestamps are not substituted for original game release dates.

Availability summaries add `is_enabled` and `last_success_at`. `GET /homelab/monitors/{id}/history?hours=24` returns dated status/latency/error samples, at most 2,000, over 1–720 hours. Summary percentages are aggregated in SQL; only the most recent 100 observed outage starts are returned. Collection and availability checks each have a concurrency limit of two. SSH terminals/live logs share a limit of four streams overall, two per host. A management result requires a new Docker/service observation after command execution; cached expected state cannot report success.

## Android compatibility verification on 2026-11-29

The running backend exposes every host/action/log/monitor route required by the Android client. `/health` retains `{ "status": "ok", "service": "nexus-backend", "version": "0.1.0" }`. Capacitor, Ionic, localhost HTTP/HTTPS and Tailscale HTTPS CORS preflights were verified. Android confirmation dialogs send `confirmed: true` with the authenticated owner session; no additional `current_password` is required. Backend branch preparation does not change Android's `androidScheme: "http"` or native implementation.

## Web and Android client compatibility — 2026-11-29

The web Home Server module consumes these backend endpoints under eleven `/homelab/:section` routes. Monitor summaries add nullable `host_id` for selected-server filtering. Existing service shortcuts remain available via `/system/servers/shortcuts`.

The shared web API helper accepts optional `timeoutMs` as its third argument. Management requests use longer bounded timeouts to allow command completion and fresh state verification; action requests are never automatically retried. Caller abort signals remain effective. Preserve Android token persistence, typed HTTP errors, offline events and last-sync handling when reconciling this helper.

## Library preferences, ordering and favorites - 2026-11-29

Migration `006_library_preferences` adds `user_preferences.library_settings` and nullable `library_items.custom_sort_position`, preserving existing rows. Run `alembic upgrade head` before starting the updated backend against an existing database; the Docker entry point already does this.

- `GET /system/preferences` adds `library_settings`, keyed by `gaming`, `library`, `watch`, or `read`.
- `PATCH /system/library-preferences/{scope}` merges supplied `sort_by`, `sort_dir: asc|desc`, `view_mode: grid|list|compact`, and `card_size: small|medium|large`. Independent field patches preserve other choices. Gaming routes share a scope; a saved sort takes precedence over a route's initial default.
- `GET /library?media_type=game&sort_by=custom` applies saved positions before newly added games. Unranked games follow in title order. Other sorts preserve the saved arrangement.
- `POST /library/order`, body `{ "item_id": "game ID", "placement": "top|bottom|up|down|before|after", "target_id": "optional game ID" }`, moves an owned game and returns `{ "order": ["game IDs"] }`. Before/after require another owned target. Up/down support movement across pages. Provider sync does not modify this order.
- Favorites retain `PATCH /library/{id}` with `is_favorite`. Category routes are `/gaming/favorites`, `/watch/favorites`, `/read/favorites`; `/personal/favorites` retains the combined view. They use existing favorite filters on `/library`, `/watch/all-media`, and `/read/series` respectively.

The shared client updates favorite caches immediately, rolls back failures, and reconciles relevant views after saving. Search is debounced/cancellable, and intentional cancellation does not signal a server outage. Games use 48-item pagination so titles beyond the former 100-item display remain accessible. Display preferences are saved per account with a local startup cache scoped to the account and server.

## Samba storage sharing - 2026-11-29

The configured, fingerprint-pinned SSH connection must be enabled for management. Share existing mounted storage directories using an existing Samba account. A saved SSH password can authenticate sudo through stdin; it is absent from command arguments, browser state and logs. Key-only hosts require suitable existing server privileges. Nexus installs no sudo rules.

1. `GET /homelab/hosts/{id}/smb/options`: mounted drives, Samba account names, share metadata and a configuration hash.
2. `POST /homelab/hosts/{id}/smb/preview`: `{ "name": "Media", "path": "/media/drive/folder", "username": "samba-user", "read_only": true }`. Validates the directory, account and filesystem access; returns normalized `share` plus `configuration_hash`.
3. `POST /homelab/hosts/{id}/smb/approve`: the share plus preview `configuration_hash` and `confirmed: true`, using the signed-in owner session. Returns a one-use approval expiring in 90 seconds. A changed configuration requires another review.
4. `POST /homelab/hosts/{id}/smb/execute`: the same share/hash plus `approval`. Validates candidate configuration with `testparm`, backs up existing files under `/var/backups/nexus-samba`, writes Nexus-managed share definitions, reloads Samba, and verifies new discovery. Existing names cannot be replaced. Application failures restore previous files; results are audited.

Responses distinguish `configuration_verified` from `client_access_verified`: successful configuration does not assert that another device authenticated. The selected Samba account's directory access is checked; filesystem permissions remain intact.

System-service actions retain allowlists and one-use approvals while using the saved SSH password for sudo when available. Terminal OSC cleaning preserves command output, and active terminal/log connections survive normal pool age eviction. SMART availability is unavailable when no actual health or temperature measurement is returned.