# Epic integration and homelab backend verification

Implemented 2026-11-28; final checks completed 2026-11-29 (Asia/Calcutta). Backend runs locally at 127.0.0.1:8000; shared web development server is 127.0.0.1:5173. Android is developed separately by Antigravity. This report describes implemented backend behavior, real account/server results and remaining integration work.

## Live Epic account results

The user completed Epic browser authentication. Nexus exchanged the one-use code, stored encrypted tokens, verified the account and completed a real library sync. The initial live response exposed nullable catalog fields; regression coverage and normalization were corrected. Further live inspection found Epic's actual `acquisitionDate` field and explicit publisher attributes, which are now mapped without substituting store creation dates for game release dates.

| Capability | Actual result |
| --- | --- |
| Ownership / uninstalled games | 124 Epic app records mapped to 114 canonical games; 111 new items and three links to existing Steam games |
| Historical playtime | 43 canonical games have reported aggregates; 1,683,179 seconds = 467h 32m 59s; the other 71 remain unknown |
| Last played / recent sessions | Not returned: this account's playtime records contain accountId, artifactId and totalTime. No dates/sessions were invented |
| Descriptions / developers | Present on all 114 canonical games |
| Publisher | One explicit publisher supplied through catalog attributes; other values remain unknown |
| Acquisition dates | Actual timestamps persisted for all 124 ownership records; these do not distinguish paid purchases from free claims |
| Achievements | 90 provider achievement records persisted, with available unlock/progress data retained. This is not a claim that the complete achievement catalog is available for every game |
| Artwork | 110 canonical games have covers, 108 have banners. Missing images remain missing |
| Screenshots | No Screenshot image entries were returned by this catalog; zero imported |
| DLC | 35 distinct owned app records linked to base-game ownership; store DLC listings alone are not treated as owned |
| Editions / platforms | Separate app identities, launcher assets and release-info platform metadata retained; same-title records can map to a canonical game while ownership remains distinct |
| Original release dates / genres | Not returned in the selected catalog fields. Store categories/dateAdded/creationDate are not substituted |
| Cloud-save metadata | 70 filename/hash/lastModified/size records retrieved. Signed links were excluded; no save contents were downloaded |
| Account | Account identity/display name verified; profile picture and creation date were not returned |
| Wishlist / receipts / purchase prices | Not implemented through this integration; no fabricated history |
| Local install/update state | Not known without a local launcher/agent; no official Epic launcher is required for ownership sync |

The account remains connected, unpaused, with a 360-minute interval. Cloud metadata collection is enabled; it can be disabled in the Epic panel. The successful initial worker used 98.682s elapsed and 2.203s CPU. A cached metadata pass used 28.984s / 2.078s CPU; the cloud metadata pass used 32.206s / 2.641s CPU. Peak RSS is unavailable for this Windows worker, rather than reported as zero.

Imported provider totals are retained separately. A canonical game's imported baseline uses the largest known provider aggregate, preserving manual sessions, adjustments and display overrides. This deliberately avoids adding potentially overlapping lifetime totals across Steam/Epic or multiple Epic app variants. The status endpoint distinguishes `imported_games=114` from `owned_app_records=124`.

## Implemented Epic backend

Legendary 0.21.1 is pinned and isolated behind a short-lived stdin/stdout JSON worker. No GUI, launcher, Wine, GPU, installer or per-feature container is involved. Epic login/2FA happens on Epic's site. Nexus authorization attempts expire after ten minutes and are single-use. Account identity is pinned during reauthentication. Tokens stay encrypted in PostgreSQL, refresh rotations are committed before optional library retrieval, and disconnect removes local tokens while preserving games.

Background synchronization uses persistent jobs, bounded execution time, cross-process leases, configurable intervals, manual Sync Now and retry backoff. Catalog data caches for seven days and achievement responses for 24 hours, independently and per connection. Optional request failures retain previous known metadata. Manual metadata overrides and uploaded artwork remain authoritative.

Research sources were Legendary, PlayniteExtensions' Epic account/playtime implementation and Heroic's Legendary architecture. The historical playtime endpoint follows the Playnite implementation; its totalTime values are seconds. Legendary's GPL license/worker notice are included in the backend image; see `backend/THIRD_PARTY_NOTICES.md`.

## Actual HP T630 discovery

The authorized server at 192.168.1.96:22 identifies as honey-HP-t630-Thin-Client, Ubuntu 26.04 LTS, x86_64 AMD Embedded G-Series GX-420GI, four logical CPUs, 15,128,338,432 bytes usable RAM and 4,294,963,200 bytes swap. Tailscale was running at 100.113.3.11 with 12 peers at initial discovery.

There are 18 Docker containers and six Compose projects: frigate, homepage, immich, kavita, komga and nextcloud. Running apps include Komga, Kavita, Nextcloud/PostgreSQL, Immich/PostgreSQL/ML/Redis, Frigate and Homepage; older stopped containers are preserved. Ten containers are associated with those Compose projects. All 18 now expose safe projected inspect fields (start time, restart count, mounts, networks and health where present). A missing Health field in Docker templates was handled explicitly so containers without a health check do not invalidate the entire inspection batch.

Discovery found 216 system services, mounted ZORO/SANJI drives and actual Samba shares, network interfaces/counters and Tailscale state. Temperature and SMART information are returned only when the host exposes them to the configured account. No tools, permissions, Samba settings, drives or software were modified remotely.

## Homelab APIs and monitoring

The server is saved with encrypted SSH credentials and the existing trusted host-key fingerprint. Read-only background monitoring is active. Management and terminal remain disabled. SSH, Komga, Kavita, Nextcloud, Immich, Frigate and Homepage availability checks were all online; current status and timestamps are observations, not a guarantee of uninterrupted uptime.

The backend implements multi-host configuration, connection testing/discovery, snapshot/history, Docker/container/Compose inventory, services, NAS/storage, SMB, network/Tailscale, availability/history, bounded logs/SSE, optional WebSocket terminal, alerts and audited management actions. Both clients use the same API. Connection errors distinguish authentication failure, key mismatch, unavailable credentials, reachability and lost connections. Cached data retains timestamps during failures.

Defaults: hardware/Docker/network 30s, services/SMB 60s, storage 300s, health 900s, application checks 60s. History defaults to 14 days per host (configurable 1–90); availability keeps 30 days. Two host collectors and two availability checks can run concurrently; SSH transports are reused with timeouts/backoff. Terminal/live logs share four streams total/two per host. History responses are bounded and availability summaries aggregate in SQL rather than loading every sample.

Management commands are fixed and host-scoped. Container start/stop/restart/pause/unpause and existing Compose-container group start/stop/restart require confirmation plus fresh Nexus-password authentication and one-use approvals. Service actions require an explicit allowlist and pre-existing narrow permissions. Critical connectivity services are protected. A fresh post-command observation must confirm the result; cached state cannot report success. Audit entries retain outcomes. No delete/prune/volume-removal endpoint, automatic recovery rule or unrestricted sudo grant was added.

Live disruptive actions were not tested. Management logic was verified with controlled mocks, including missing confirmation/reauthentication, injection, protected services, replay and stale-state rejection. Optional terminal/log streaming APIs are implemented, but end-to-end UI/phone use remains part of integration verification.

## Resource measurements

The full remote read-only collector measured 4.323s elapsed, 0.037s self CPU and 15,704,064 bytes peak RSS. These measurements exclude Docker CLI child processes and Nexus itself. Collection intervals avoid repeating full storage/health discovery every 30 seconds. The Windows backend working set was approximately 127.5 MB during one short live sample; this is not a measured Linux-server deployment budget. The application has not been deployed to the HP T630 during this task.

## Data preservation, security and deployment

All 147 pre-import library items and 611 books were retained. The Epic import added 111 items, bringing the database to 258 library items; three Steam titles were reused. Existing personal data, provider connections and Komga image proxy were preserved. A live 20th Century Boys proxy request still returned HTTP 200/image/jpeg.

The old Windows process encrypted provider credentials with its development-derived key while root `.env` specified a different app secret. The three original provider credentials were verified and re-encrypted under a new independent credential key in ignored `.env`. All five current encrypted records (four providers plus the SSH host) were subsequently verified readable. Existing local login sessions were preserved. Production should use a strong JWT key and retain the independent credential key; see `DEPLOYMENT.md`.

Pre-change PostgreSQL backup and paired post-import database/configuration backups are private in ignored `storage/backups`. No secrets were committed or included in the Docker build context. Images exclude `.env`, local databases and diagnostic backups. Compose binds Nexus/database/backend ports to loopback by default; use private Tailscale Serve for remote access. Nginx/Vite forward WebSocket upgrades; Nginx disables SSE buffering. No Docker socket is mounted.

The previously supplied SSH password has not been changed. Remote administration stays disabled until stronger credentials or a dedicated key are configured securely. This task did not modify the remote password, authorized_keys or sudo configuration.

## Validation

- Windows backend: 40 tests passed after final changes.
- Linux backend image: 40 tests passed after final changes.
- Shared frontend TypeScript/Vite production build: passed; existing approximately 860 KB main-bundle warning remains.
- Backend/frontend Compose builds: passed with Node 22 and Python 3.13.
- Nginx `-t` and Compose `config --quiet`: passed.
- Fresh SQLite Alembic upgrade through `005_homelab`: passed.
- Network-isolated PostgreSQL 16 restore of the real pre-change backup plus Alembic: passed, preserving 147 library items/611 books and reaching `005_homelab`.
- Live API verification: Epic completed imports; library provider filter returned 114 games; analytics, Komga artwork, homelab hosts, availability and dated history returned successful responses.
- Tests retain a Starlette/httpx deprecation warning; it is not a failing check.

## Android coordination and remaining work

Antigravity owns `D:/Projects/nexus-android` / `feature/android-app`. Latest reviewed commit is `3fa4484`; the worktree was clean and its TypeScript check passed. Antigravity's docs record APK build and ADB installation as completed, but Codex has not independently verified the phone. Codex made no Android-worktree/native edits.

Final integration remains pending. The current Android container/service action dialog sends only `confirmed: true`; it must collect/send `current_password` too, and preserve denied/unverified states. The current shared Epic preference component must be picked up so it PATCHes only mutable settings. Additional Home Server navigation/configuration/history/terminal UI remains client work. Review shared files and the Android delta after baseline `392db93`; that baseline contains an intermediate backend snapshot and must not overwrite the current backend. Re-run combined tests/builds and phone checks before merging. The backend working tree retains existing user work and is not yet committed or merged.


## Web frontend follow-up — 2026-11-29

Codex implemented the complete web Home Server section; Android remains Antigravity-owned. Eleven routed pages cover the dashboard, multi-host/SSH configuration, Docker inventory, Compose, system services, storage/health, network/Tailscale, SMB, logs and history. Real host telemetry was visually verified in the running web app. A separate disposable browser QA instance verified page rendering, confirmation/reauthentication and audit flows using fake SSH, SSE output, fingerprint trust gating, empty-state behavior and a narrow responsive layout. No live remote disruptive command was executed. Password rejection clears the input; successful actions require backend verified state. The optional terminal remains disabled for the real host and was not exercised as a live administrative session. History handles UTC timestamps consistently across PostgreSQL and SQLite and renders sample JSON on demand. Existing service shortcuts remain accessible.
