# Nexus integration handoff

Updated 2026-11-29 (Asia/Calcutta).

## Current project state

**Owner controls follow-up:** deployed images are `owner-controls-20261129` from `c1572f4`. Authenticated HomeLab actions/settings/terminal/SMB no longer require a repeated Nexus password. Availability pause is explicitly labelled as monitoring only. Komga was stopped through the live web action, independently confirmed unreachable on port 25600, and intentionally left stopped. Its monitor remains paused. 58 backend tests passed on Windows and Linux; production images/build and live terminal/settings/actions passed. No APK rebuilt. See the migration record for the paired backup and release location.

**GitHub APK publication:** [v0.3.0 — Android Preview](https://github.com/Manojreddypalla/Nexus/releases/tag/v0.3.0) is published as a prerelease with `Nexus-0.3.0-debug.apk` and `SHA256SUMS`. Tag points to `9c0cd70`, preserving the exact merged Android source used for the artifact. APK signature and public download checksum passed. This publishes the existing debug artifact; no release keystore, native source changes, or CI/CD pipeline were introduced. The main branch and unrelated uncommitted deployment work were left untouched by publication.

**Server migration completed 2026-11-29:** production Nexus runs in Docker on `192.168.1.96`, at `http://192.168.1.96:8088`. Windows backend is stopped. See [migration record and recovery procedure](SERVER_MIGRATION_2026-11-29.md) for exact paths, image tags, backups, credential handling, Android setup, and verification. HTTPS is deferred by user choice. The merged Android app was rebuilt successfully as a debug APK; native Android source/configuration was unchanged.

The backend, website, and Android implementation were integrated in commit `b9011af`, followed by integration fixes in `100fc04` and Android interface updates through `9c0cd70`. Use the main project directory for continued development.

## Client compatibility

Changes to App.tsx, Layout.tsx, api.ts, and serverConfig.ts must preserve both website and Android behavior, including native authentication persistence and server configuration.

## Implemented behavior

- Eleven web Home Server routes: `/homelab/{overview,servers,containers,compose,services,storage,network,smb,ssh,logs,history}`. Desktop navigation is collapsible; narrow browsers have a page selector.
- Multiple hosts, fingerprint-verified SSH configuration, encrypted backend credentials, read-only telemetry, Docker/Compose/system services, storage/SMB/network, history, availability, settings, audit, logs/SSE and an optional line terminal.
- Management requires explicit enablement, exact confirmation, an authenticated owner session, one-use approval and a newly observed resulting state. No delete/prune or automatic recovery operation exists.
- Epic uses pinned Legendary 0.21.1 in a headless JSON worker; browser login/2FA stays on Epic. Tokens are encrypted; refresh rotations persist before optional metadata retrieval; leases prevent overlap. Default sync: six hours. Catalog/achievement caches expire independently at seven days/24 hours.
- Provider ownership and nullable playtime remain separate. Canonical imported baseline uses the largest known provider aggregate; manual sessions/adjustments/overrides remain intact. Lifetime imports create no fictional dated sessions.
- Android retains native token persistence, More/offline UX and its configured HTTP scheme for trusted LAN support. SSH and Legendary never run on Android.
- Additive migrations: 004_epic_integration and 005_homelab. Preserve PostgreSQL and artwork volumes.

## Evidence collected before the library and HomeLab repair

- Real Epic account: 124 app records mapped to 114 canonical games (111 new, three existing Steam matches); 43 with reported playtime totaling 1,683,179 seconds; 90 achievement records; 124 acquisition timestamps; 35 owned DLC links; 70 cloud-save metadata records. These are dated verification results, not current inventory promises.
- HP T630: 18 containers, six Compose projects, 216 services, mounted ZORO/SANJI/Samba and Tailscale. Seven availability checks were online. Actual temperature/SMART availability remains explicit.
- Live web Overview visually checked against real telemetry. All resource pages and control-flow UI checked in a disposable fake-SSH environment, including rejection/cleared passwords, verified simulated actions, audit, bounded/SSE logs, fingerprint gating, empty states and a 390px layout.
- No live disruptive homelab control was tested. The earlier discovery was read-only. At migration time, the current database already had management and terminal enabled; those saved choices were preserved. Stronger SSH credentials or a dedicated key remain recommended before administration. Only the new Nexus containers were restarted for migration verification.
- All 147 pre-import items and 611 books were preserved; Epic added 111 items. Komga's 20th Century Boys artwork proxy still returned HTTP 200.
- Existing provider credentials were re-encrypted under an independent credential key in ignored .env. Five encrypted records were verified readable. Keep the key with its matching database.

## Validation and integration repairs

Before integration, both Windows and Linux backend suites passed 40 tests; frontend production and Docker builds passed. An isolated restore of the actual PostgreSQL backup upgraded through 005_homelab with original item/book counts intact.

Post-integration verification passed all 40 backend tests, the merged web production build, frontend Docker build, Nginx configuration validation and Compose configuration validation. The Linux backend image also passed 40 tests; backend source matches the tested integration branch. The merged narrow-browser page selector was verified at 390px without horizontal page overflow or browser console errors. The native Android files were checked against commit `ec26775`. A Docker Desktop missing-cache-snapshot error was resolved by rebuilding the backend without cache; no running database/container/volume was changed.

The shared API helper preserves Android typed errors/persisted tokens/last-sync behavior while adding an optional timeout argument and linked caller cancellation. Management requests use bounded longer timeouts without automatic retry. A web page selector preserves access to all eleven views after the Android More navigation reconciliation.

Earlier Android verification recorded debug APK compilation, ADB installation, and a successful backend connection. Physical-device installation was not repeated during the later APK publication. Recheck the device after shared-client changes.

## Documentation and next work

- [Documentation index](README.md): user/operator/developer reading order.
- [Web operator guide](HOMELAB_WEB_GUIDE.md): page matrix, SSH trust, settings, actions, logs, history and troubleshooting.
- [API contract](API_CONTRACT.md): implemented endpoint shapes, authentication, nullable fields and streaming.
- [Deployment](DEPLOYMENT.md): persistence, paired backups, credential keys and Windows-to-Linux migration.
- [Verification report](EPIC_HOMELAB_REPORT.md): dated results, measurements and limitations.
- [Engineering invariants](ENGINEERING.md): flush before aggregates, preserve overrides/artwork and exclude secrets from exports.

Keep the eight-item Read section, four-tab Statistics, Previously Played status, precise durations and entertainment data intact. The existing large web-bundle warning and Starlette/httpx deprecation warning are known non-failing checks. Wishlist, payment receipts, screenshot/genre/original-release enrichment and local launcher state are not provided by the current Epic integration when not returned by its source APIs.

Nexus is deployed to the HP T630 as recorded above. Browser terminal UI is line-oriented; live terminal administration and live management controls still require deliberate owner-led verification. Do not put .env, dumps, keys, signing secrets or private diagnostic snapshots into Git.

## Library and HomeLab repair - 2026-11-29

Source changes implement persistent Gaming sort/view/card preferences, custom game ordering, optimistic favorites with rollback, category Favorites navigation, distinct mobile Small Cards, lazy artwork/page loading, batched library SQL, provider-image caching, the Nexus favicon, terminal output correction, sudo handling, and Samba share creation. The repairs are deployed as `nexus-backend:repair-b4fc605` and `nexus-frontend:repair-b4fc605`, from source commit `b4fc6059929907365c9a3e683aa512860fbbe463`. Migration `006_library_preferences` is applied. No APK was built or published for this repair.

Verification: 57 backend tests passed in the Linux backend image with updated source. The frontend production build and three terminal-text checks passed. An isolated PostgreSQL schema upgraded from 005 to 006 while preserving a user, game and personalization; the test database/role and uploaded QA source were removed. Updated Nginx and local Compose configuration validated. Responsive Edge checks covered 320/360/390/768/1280 pixels and all card sizes, saved settings across reload/detail navigation and another browser context, immediate favorites and failed-save rollback, custom movement and category Favorites. These are browser checks, not physical Android/device verification.

Live checks: Docker start/pause/unpause and Compose restart/stop were verified through the deployed API against a disposable workload. The updated service-command path started/restarted/stopped a temporary runtime unit. A temporary share created by the Samba helper was read through Windows SMB, preserving existing shares; the original configuration hash was restored. The deployed terminal defect was reproduced and fixed output verified with the updated frontend through the actual backend. The test workload, service, share and directory were removed; existing applications were not restarted. Hardware/Docker/storage/network/SMB discovery, recent and streamed logs, history and all seven configured availability checks responded. Disk SMART status and temperatures remain unreported and are represented as unavailable in the updated collector.

Performance: a read-only comparison on the server's 179-game library returned identical card data while reducing SQL queries from 1,075 to 7 and function time from 2,419 ms to 231 ms. This compares algorithms without deploying or migrating production. The deployed Games HTTP baseline was 2,610 ms for 48 items. The entry JavaScript decreased from 883 KB to approximately 333 KB; other pages load on demand. Browser favorite feedback appeared in 44 ms before a delayed save completed in the initial check. No production latency improvement or physical-phone timing is asserted before deployment/device testing.

### Live repair deployment

Only Nexus backend/frontend were recreated; PostgreSQL and the other home-server applications retained their existing uptime. The pre-upgrade paired backup is `/home/honey/nexus/storage/backups/nexus-20261129T113833Z` (database, private environment, Compose configuration, image list and artwork checksums). Active source/build artifacts are under `/home/honey/nexus/releases/repair-b4fc605`; the earlier `/home/honey/nexus/source` remains a historical snapshot. Previous image tags are retained for rollback.

After deployment, measured LAN requests returned Games in 326 ms (179 total, 48 returned), Watch in 133 ms (42 items), and Read in 150 ms (34 series), versus pre-upgrade observations of 2,610/816/146 ms. These are individual live checks, not latency guarantees. Category favorites pages and terminal command output passed against the deployed website without changing personal favorite/sort choices. A share was created through the deployed mobile-width form, verified through its actual approval/execute endpoints, and read through Windows SMB; cleanup restored the original Samba configuration hash and removed the temporary directory. Compression, immutable asset caching, favicon, persisted-preferences response and mounted-drive options were verified. A proxied Komga image returned 200 in 60 ms and again in 13 ms with caching.

The live Games page was opened and signed in on the Omen for owner testing at `http://192.168.1.96:8088/gaming/all`. Existing installed Android APKs retain their bundled UI assets; their backend requests benefit from the server update, while shared UI fixes are available for a future rebuild. Physical-device verification and a new APK were not performed.
