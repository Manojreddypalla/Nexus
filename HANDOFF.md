# Nexus integration handoff

Updated 2026-11-29 (Asia/Calcutta).

## Current project state

Antigravity combined the backend, web and Android changes in `D:/Projects/nexus` and committed the integration as `b9011af` on `main`. The temporary `D:/Projects/nexus-backend-integration` worktree was removed at the user's request. Its backend/web commits remain preserved on `codex/backend-epic-homelab` (`a463fc6`, `067b371`). Use the main project directory for continued development.

Post-integration validation is complete. Codex is publishing the documented result to `origin/main` at the user's request. The publication commit is identified in the chat/Git history; no commit can include its own final hash.

## Ownership

- **Codex:** website frontend, FastAPI/backend, Epic Games, homelab, database migrations, deployment documentation and integrated verification.
- **Antigravity:** Android/Capacitor implementation, native UX, APK builds and physical-device checks.
- Preserve native Android files and Android-specific shared behavior. Changes to App.tsx, Layout.tsx, api.ts and serverConfig.ts must keep both web and native paths functional.

Earlier instructions assigning web Home Server implementation to Antigravity are superseded.

## Implemented behavior

- Eleven web Home Server routes: `/homelab/{overview,servers,containers,compose,services,storage,network,smb,ssh,logs,history}`. Desktop navigation is collapsible; narrow browsers have a page selector.
- Multiple hosts, fingerprint-verified SSH configuration, encrypted backend credentials, read-only telemetry, Docker/Compose/system services, storage/SMB/network, history, availability, settings, audit, logs/SSE and an optional line terminal.
- Management requires explicit enablement, exact confirmation, fresh Nexus-password reauthentication, one-use approval and a newly observed resulting state. No delete/prune or automatic recovery operation exists.
- Epic uses pinned Legendary 0.21.1 in a headless JSON worker; browser login/2FA stays on Epic. Tokens are encrypted; refresh rotations persist before optional metadata retrieval; leases prevent overlap. Default sync: six hours. Catalog/achievement caches expire independently at seven days/24 hours.
- Provider ownership and nullable playtime remain separate. Canonical imported baseline uses the largest known provider aggregate; manual sessions/adjustments/overrides remain intact. Lifetime imports create no fictional dated sessions.
- Android retains native token persistence, More/offline UX and its configured HTTP scheme for trusted LAN support. SSH and Legendary never run on Android.
- Additive migrations: 004_epic_integration and 005_homelab. Preserve PostgreSQL and artwork volumes.

## Evidence already collected

- Real Epic account: 124 app records mapped to 114 canonical games (111 new, three existing Steam matches); 43 with reported playtime totaling 1,683,179 seconds; 90 achievement records; 124 acquisition timestamps; 35 owned DLC links; 70 cloud-save metadata records. These are dated verification results, not current inventory promises.
- HP T630: 18 containers, six Compose projects, 216 services, mounted ZORO/SANJI/Samba and Tailscale. Seven availability checks were online. Actual temperature/SMART availability remains explicit.
- Live web Overview visually checked against real telemetry. All resource pages and control-flow UI checked in a disposable fake-SSH environment, including rejection/cleared passwords, verified simulated actions, audit, bounded/SSE logs, fingerprint gating, empty states and a 390px layout.
- No live disruptive server operation was tested. The real host remains read-only; administration/terminal stay disabled pending stronger SSH credentials or a dedicated key.
- All 147 pre-import items and 611 books were preserved; Epic added 111 items. Komga's 20th Century Boys artwork proxy still returned HTTP 200.
- Existing provider credentials were re-encrypted under an independent credential key in ignored .env. Five encrypted records were verified readable. Keep the key with its matching database.

## Validation and integration repairs

Before integration, both Windows and Linux backend suites passed 40 tests; frontend production and Docker builds passed. An isolated restore of the actual PostgreSQL backup upgraded through 005_homelab with original item/book counts intact.

Post-integration verification passed all 40 backend tests, the merged web production build, frontend Docker build, Nginx configuration validation and Compose configuration validation. The Linux backend image also passed 40 tests; backend source matches the tested integration branch. The merged narrow-browser page selector was verified at 390px without horizontal page overflow or browser console errors. Native Android files match Antigravity's `ec26775`. A Docker Desktop missing-cache-snapshot error was resolved by rebuilding the backend without cache; no running database/container/volume was changed.

The shared API helper preserves Android typed errors/persisted tokens/last-sync behavior while adding an optional timeout argument and linked caller cancellation. Management requests use bounded longer timeouts without automatic retry. A web page selector preserves access to all eleven views after the Android More navigation reconciliation.

Antigravity reports debug APK compilation, ADB installation and successful backend connection. Codex has not independently verified the physical phone; final APK/device checks after shared-code changes remain Android-owner work.

## Documentation and next work

- [Documentation index](docs/README.md): user/operator/developer reading order.
- [Web operator guide](docs/HOMELAB_WEB_GUIDE.md): page matrix, SSH trust, settings, actions, logs, history and troubleshooting.
- [API contract](API_CONTRACT.md): implemented endpoint shapes, authentication, nullable fields and streaming.
- [Deployment](DEPLOYMENT.md): persistence, paired backups, credential keys and Windows-to-Linux migration.
- [Verification report](docs/EPIC_HOMELAB_REPORT.md): dated results, measurements and limitations.
- [Engineering invariants](AGENT.md): flush before aggregates, preserve overrides/artwork and exclude secrets from exports.

Keep the eight-item Read section, four-tab Statistics, Previously Played status, precise durations and entertainment data intact. The existing large web-bundle warning and Starlette/httpx deprecation warning are known non-failing checks. Wishlist, payment receipts, screenshot/genre/original-release enrichment and local launcher state are not provided by the current Epic integration when not returned by its source APIs.

Nexus has not been deployed to the HP T630 by this task. Browser terminal UI is line-oriented; live terminal administration and live management controls still require deliberate owner-led verification. Do not put .env, dumps, keys, signing secrets or private diagnostic snapshots into Git.
