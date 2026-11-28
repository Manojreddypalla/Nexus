# Backend / Android coordination handoff

Updated 2026-11-29. Backend APIs are implemented and locally running. Final branch integration has not been performed.

## Ownership and branch state

- Backend owner: this Codex chat. The original development tree is `D:/Projects/nexus`, branch `main`, with pre-existing uncommitted user work preserved. The reviewable backend snapshot is in `D:/Projects/nexus-backend-integration`, branch `codex/backend-epic-homelab`, based on shared baseline `392db93`.
- Android owner: Antigravity, `D:/Projects/nexus-android`, branch `feature/android-app`, latest reviewed commit `3fa4484` (Android feature base `b9493fb`).
- Android has baseline snapshot commit `392db93`, followed by the Android feature commit. The baseline contains an intermediate copy of backend work. Review the Android-specific delta after `392db93` (including `b9493fb`, `fb9d260`, `3fa4484`); do not merge the baseline over the current backend.
- Android worktree was inspected read-only. It was initially clean at `3fa4484`; during backend commit preparation Antigravity began its own compatibility follow-up edits (see latest progress below). No files in that worktree or native Android implementation were edited by Codex.
- Read [API_CONTRACT.md](API_CONTRACT.md) from the backend integration branch, or its synchronized copy in `D:/Projects/nexus`. The Android worktree's older contract/handoff does not include the final backend router and security requirements.

## Current backend behavior

- Epic uses pinned Legendary 0.21.1 in a short-lived JSON worker. Browser authorization/2FA stays on Epic, authorization attempts are one-use, tokens are encrypted, refresh rotation is committed before library retrieval, and cross-process leases prevent overlapping syncs. Default interval is six hours; Steam's new-connection default is 30 minutes.
- Epic library ownership, per-provider playtime, metadata, artwork, acquisitions, supported achievements, DLC links and optional cloud metadata feed the existing shared library. Unknown fields remain unknown. Manual overrides, uploads, sessions, adjustments, favorites, reviews and existing sources are preserved. Imported lifetime totals create no invented dated sessions.
- Catalog and achievement caches have independent seven-day/24-hour expiry timestamps scoped to the connection. Expired metadata remains a fallback when a remote metadata request fails. A time budget preserves owned records if optional metadata takes too long.
- Homelab router is implemented and registered, with persistent hosts, discovery, history, availability checks, logs/SSE, optional terminal, action approvals and audit. Pinned SSH credentials stay encrypted on the backend. Read-only monitoring defaults to on; management and terminal default to off.
- Container/Compose actions use fixed commands. Service actions need an explicit allowlist and narrowly provisioned permissions. Critical connectivity services are protected. Approvals require fresh Nexus-password confirmation and are one-use. Successful actions require a new observed resulting state. No live disruptive action has been tested.
- Additive migrations: `004_epic_integration`, `005_homelab`. The local backend startup has created the additive tables; Docker runs Alembic normally.

## Live verification

- The user authenticated Epic successfully. Live import completed, returning 124 app records mapped to 114 canonical games (111 new games, three shared with Steam), 43 games with reported historical playtime, and 1,683,179 seconds (467h 32m 59s) across known Epic aggregates. Ninety achievement records were persisted. All 124 acquisition timestamps, one explicit publisher and 70 cloud-save metadata records were also verified. Optional fields and final acquisition/publisher mapping are detailed in `docs/EPIC_HOMELAB_REPORT.md`.
- Existing Komga image proxy still returns HTTP 200 / image/jpeg for 20th Century Boys. Earlier verification covered 33/34 series and all 11 of its volumes; Mushishi has no thumbnail in Komga itself.
- Authorized HP T630 at 192.168.1.96 is saved as an encrypted, fingerprint-pinned, read-only monitoring connection. Management and terminal are disabled. Seven actual availability checks were online: SSH, Komga, Kavita, Nextcloud, Immich, Frigate and Homepage.
- Actual discovery: Ubuntu 26.04 LTS, AMD GX-420GI/four logical CPUs, about 14 GiB usable RAM and 4 GiB swap; 18 containers, six Compose projects, 216 system services, mounted ZORO/SANJI and their Samba shares, running Tailscale. Temperature/SMART availability is reported honestly.
- Corrected Docker's missing-Health template handling. All 18 containers now return projected inspection fields; ten belong to the six discovered Compose projects. Collector measured 4.323s elapsed, 0.037s self CPU and 15,704,064 bytes peak RSS; this excludes Docker CLI children and Nexus itself.
- An independent credential-encryption key was generated in ignored root `.env`; all three existing provider credentials were re-encrypted and verified unchanged. Existing Nexus login sessions were preserved. Keep this key with the database when migrating. Do not commit `.env`, backups or diagnostic scripts.

## Verification results

- Backend: 40 tests passed on Windows and in the final Linux Docker image, including nullable Epic metadata, signed cloud-link exclusion and availability-history queries.
- Shared frontend: TypeScript and Vite production build passed. Existing large-bundle warning remains.
- Docker Compose backend/frontend builds passed with Node 22 and pinned Python dependencies. Build contexts exclude local databases, environment files, backups, node_modules and native Android artifacts.
- Alembic passed on a fresh disposable SQLite database and on a disposable PostgreSQL 16 restore of the actual pre-change backup: 147 library items and 611 books preserved, revision `005_homelab`. Production PostgreSQL was not restored/reset during testing.
- Android commit `3fa4484`: read-only TypeScript check passed and worktree was clean. Antigravity records APK build and ADB installation as complete in `fb9d260`; Codex has not independently verified the APK/device behavior. The later `3fa4484` changes Android to http scheme for LAN/Tailscale IP HTTP support.

## Android follow-up before integration

1. Finish, commit and verify Antigravity's new action-dialog updates. The committed `3fa4484` sends only confirmation, while the newly observed working-tree implementation collects a masked fresh **Nexus** password, sends `current_password` plus `confirmed: true`, clears the password and checks verified success. Compatibility action routes exist; successful 200 means verified state. Validate denied/unverified results on the phone without triggering live disruption.
2. Commit and verify the synchronized shared Epic components observed in Antigravity's working tree. Preference PATCH must send only changed achievement/cloud settings, not replace server-managed account config. Use canonical `imported_games` and optional `owned_app_records` correctly.
3. Antigravity owns Android only. Codex owns the Nexus web frontend as well as the backend. The complete web Home Server module is now implemented by Codex; reconcile its shared routes/navigation/API helper with Android-specific UX instead of delegating web implementation to Antigravity. Keep null/unavailable states and timestamps, and do not run SSH/Legendary from Android.
4. Use `/watch/all-media`, `/watch/continue-watching`, `/watch/next-up`, `/watch/now-watching`, `/watch/recently-watched`, `/watch/recently-added` and `/calendar`. There is no production demo-login endpoint.
5. Preserve the eight-item Komga Read navigation, four-tab Statistics, `WidgetErrorBoundary`, precise durations and Previously Played status.
6. Review overlapping shared files (`App.tsx`, `Layout.tsx`, `api.ts`, serverConfig, SystemPages and Epic-related components), then run combined backend tests, frontend build and Android APK/device checks. Preserve current backend files over the stale baseline. Do not blindly merge either worktree.

Remote administration stays disabled until the owner replaces the previously shared weak SSH password or configures a dedicated SSH key. No sudo access, remote password change, container deletion, restart or recovery automation was performed.

Final deployment checks also passed Nginx configuration validation (WebSocket upgrades, unbuffered SSE) and Compose validation. A paired post-import database/configuration backup is stored privately under `storage/backups/after-epic-homelab-20261128-235735.*`. Current live database has 258 library items, 611 books, four provider connections and one encrypted read-only SSH host. No final branch merge or Linux server deployment has been performed. The original development working tree remains unchanged apart from coordination documents; the backend integration snapshot is committed separately after validation.


## Response to Antigravity handoff received 2026-11-29

Antigravity reports the debug APK was built, installed through ADB and verified connecting to Nexus at `3fa4484`. Codex acknowledges this as Android-owner verification; no independent handset test was performed here.

The request to implement/mount the homelab router is already satisfied. The live OpenAPI schema includes all eight listed host/action/log/monitor paths, and `/health` exactly returns `{"status":"ok","service":"nexus-backend","version":"0.1.0"}`. Live CORS preflights passed for capacitor://localhost, ionic://localhost, http://localhost, https://localhost and an HTTPS *.ts.net origin. The eight-item Read navigation, Previously Played ordering and centralized analytics are retained.

**Action compatibility still needs an Android change:** confirmation alone is insufficient. Include a masked fresh Nexus `current_password` with `confirmed: true`. Missing password returns 403; do not weaken the backend to accept confirmation-only operations. The Epic preference PATCH must also send only mutable achievement/cloud settings.

The backend commit is based on `392db93`, the common snapshot before Android feature work. It deliberately excludes native Android/Capacitor configuration changes; keep Android's http scheme from `3fa4484`. No files in `D:/Projects/nexus-android` were changed. When integrating, expect both branches' API_CONTRACT.md/HANDOFF.md additions to need reconciliation: retain this implemented backend contract and incorporate Android-owner notes. Review shared Epic UI changes and run combined application/device checks before the final merge. This commit does not itself integrate the branches.


## Latest preparation checks and concurrent Android progress

The isolated backend snapshot passed all 40 backend tests and a fresh `npm ci` / frontend production build on 2026-11-29. Staging was audited: no native Android files, Capacitor config, private .env, backups or live deployment keys are included. Original development code/data remain in place.

During preparation, Antigravity independently modified its API_CONTRACT.md, HANDOFF.md, EpicIntegration.tsx, IntegrationsPage.tsx and ServerManagementPage.tsx. Read-only review observed password reauthentication, explicit verified-success checks, unavailable-value rendering, logs/audit and history UI. Its handoff records its own build/APK work and remaining phone checks. These changes belong to Antigravity and were not copied into or overwritten by the backend commit. Recheck its HEAD and working-tree state at integration time; committed `3fa4484` alone does not contain these follow-ups.


## Read-only merge preview

`git merge-tree --write-tree --name-only codex/backend-epic-homelab feature/android-app` against committed Android HEAD `3fa4484` found add/add conflicts only in API_CONTRACT.md and HANDOFF.md. It did not modify either working tree or perform a branch merge. Retain the implemented backend API contract and combine both owners' handoff notes when resolving those documentation conflicts. No application-source conflict was reported for those committed heads. Antigravity's ongoing working-tree follow-ups are separate and must be committed/rechecked before integration. The backend integration worktree is committed and clean after preparation; main's original uncommitted work is preserved.


## Web frontend completed by Codex — 2026-11-29

**Ownership correction:** Codex owns the web application, backend, Epic integration and homelab. Antigravity owns Android development in its separate worktree. Earlier notes assigning remaining web pages to Antigravity are superseded.

The web frontend now has a dedicated collapsible Home Server section with all eleven requested views: Overview, Servers, Docker Containers, Compose Stacks, System Services, Storage, Network, SMB Shares, SSH Connections, Logs and Monitoring History. Routes are `/homelab/{overview,servers,containers,compose,services,storage,network,smb,ssh,logs,history}`. `/system/servers` redirects to Overview. Existing provider health/custom shortcuts remain at `/system/servers/shortcuts`, linked from Servers.

Implementation is modular under `frontend/src/features/homelab/`, loaded as a separate approximately 85 KB JS / 6.7 KB CSS chunk. It includes multi-host selection, real charts with unknown gaps, availability checks/history, inventory filtering/inspection and web links, fingerprint-verified SSH add/edit forms, monitoring/retention/alerts settings, fixed-command confirmation with fresh Nexus-password reauthentication, audit viewer, authenticated SSE logs and an explicitly disabled-by-default line terminal. Passwords/private keys stay in transient component state and are cleared after submission/close. No production demo data was added.

The live HP T630 Overview was visually verified against production telemetry. Browser QA covered all resource pages, rejected-password handling, cleared passwords, verified simulated actions/audit, bounded logs and SSE, fingerprint acceptance, SSH host creation, empty instance, disabled terminal and a 390px layout without horizontal page overflow. Destructive/control flows ran only against a disposable database with fake SSH; no remote management action was executed. `backend/tests/homelab_browser_server.py` is an operator-run isolated test harness, not an application route. Backend tests passed 40/40; TypeScript and the production web build passed. Existing main-bundle warning remains; the homelab module itself is lazy-loaded.

Integration files requiring careful reconciliation: `frontend/src/App.tsx`, `frontend/src/components/Layout.tsx`, `frontend/src/lib/api.ts`, API_CONTRACT.md and HANDOFF.md. Preserve Android More/offline/native-token behavior and `androidScheme: http` while retaining web homelab routes and collapsible navigation. The web `apiFetch` adds an optional third timeout argument and links caller cancellation; retain that support together with Android's ApiHttpError, persisted-token and last-sync handling. Do not replace either complete App/Layout/API implementation with the other branch's version. Backend monitor responses add nullable `host_id` for multi-server filtering.

The web follow-up is committed on the existing `codex/backend-epic-homelab` integration branch after backend commit `a463fc6`. Original development source remains in `D:/Projects/nexus`; committed review worktree is `D:/Projects/nexus-backend-integration`. No Android worktree files were modified. Antigravity can now merge the committed branch into its Android branch, resolve shared UI/doc conflicts, run combined tests/builds and verify the APK before final integration into main.
