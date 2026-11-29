# DEVELOPMENT_LOG.md

## Unreleased - Library responsiveness and HomeLab repairs (2026-11-29)

- Persisted account-scoped Gaming sorting, view and card size, plus saved custom ordering with mobile move controls and desktop drag handles.
- Added immediate favorite updates with rollback and separate Gaming, Watch and Read favorites, retaining the combined view.
- Fixed Small Cards on phones; added lazy artwork and page loading, debounced search, bounded image caching, compression, static asset caching and a Nexus tab icon.
- Replaced per-card SQL lookups with batched reads. A read-only real-server comparison returned identical cards in 231 ms/7 queries versus 2,419 ms/1,075 queries for the deployed algorithm.
- Fixed terminal OSC filtering that hid command output, sudo authentication for permitted service actions, active SSH stream eviction, and misleading empty SMART availability. Added reviewed, approved Samba share creation with backups and configuration validation.
- Validation and deployment limits are recorded in HANDOFF.md and ANDROID_REPAIR_REPORT.md. The website/backend are deployed on HP T630 as repair-b4fc605 with migration 006; no new APK or release asset was produced.

## Live Komga cover and metadata refresh — 2026-11-28

- Diagnosed blank reading covers: all 34 persisted series artwork records used direct authenticated Komga URLs, and the running backend had not loaded the new proxy route. Also fixed proxy content negotiation: `Accept: application/json` made Komga return 406 for thumbnails; the proxy now requests `image/*` with server-side credentials.
- Added imports from Komga's `booksMetadata` aggregation for authors/artists, summary and release date when absent from series metadata. Missing provider descriptions/authors remain empty rather than being invented.
- Backend regression suite: 23 passed; frontend production build passed. Restarted only the identified Nexus development backend with its existing PostgreSQL and verified development authentication configuration. No Komga restart or media-file modifications.
- Ran an incremental refresh: 34 items processed, 34 updated, 0 created. Verified unchanged item/book IDs, metadata overrides, ratings, reviews, local reading progress edits and favorites across the refresh.
- Live frontend image checks: 33/34 series covers load; all 11 volume covers for 20th Century Boys load. Visually verified its original cover through the Nexus frontend image URL. The remaining Mushishi series has 8 books with 0 known pages; Komga itself returns 404 for its series thumbnail and the two sampled volume thumbnails. That upstream missing-artwork case cannot be resolved by importing a nonexistent thumbnail.

## Follow-up server inspection — 2026-11-28

- Read-only SSH inspection identified stale unavailable state in all 21 Komga libraries following logged `DirectoryNotFoundException` failures accessing /SANJI/Manga. All 21 paths and five sampled book files are now readable inside the running container. No books/series are marked deleted; no remote changes or rescan were performed.
- Corrected the earlier HTTP 401 diagnosis: the audit used a different encryption configuration and silently obtained empty credentials. The existing saved API key decrypts under the development configuration and successfully fetches 34 series and 611 books, with verified provider user identity. See the follow-up section in `docs/KOMGA_STATISTICS_REPORT.md`.

## Resumed Komga / Statistics work — 2026-11-28

- Confirmed the earlier Statistics opening failure: the API returned a dictionary for `game_status_distribution`, while React expected an array and called `.map()`. Retained the corrected array contract, defensive array checks, request Retry state, and error boundaries; added widget retry.
- Completed the interrupted metadata fix: the editor submits changed fields only; historical Steam status labels depend on media type and actual playtime; backend status sorting groups active, completed, historical, and unplayed games consistently.
- Added `reading_service.py` to calculate known unread, partial, complete, and unknown book progress for Read pages, Dashboard, Statistics, and item summaries. Reading List membership now uses existing `custom_fields`, independently of reading status. Existing `plan_to_read` entries remain compatible.
- Added Komga current book-list API support with legacy fallback, optional On Deck discovery, authenticated account verification and identity pinning on successful sync, provider creation dates, authors/artists, and server-side thumbnail proxying. Failed book requests abort sync rather than reporting an incomplete library as success. Manual metadata and reading overrides remain intact.
- Unified activity classification across Dashboard, Statistics and Calendar; stopped rounding each short activity to zero before aggregation; fixed resume count truncation and unavailable measured watch duration when only estimates exist. Gaming session statistics respect the selected date range.
- Preserved the fixed eight-entry Read navigation and unified series grid/list, filters, and pagination. Genre choices now span matching series rather than only the current page. Category changes reset pagination/sorting. Continue Reading uses a provider reader URL and offers Open in Komga.
- Validation: backend regression suite and frontend production build; isolated empty-instance browser checks for Statistics direct navigation, refresh, sidebar navigation, all four tabs, and phone/tablet reading layouts. See `docs/KOMGA_STATISTICS_REPORT.md` for exact results and remaining limitations.
- Production audit used read-only PostgreSQL transactions: 147 library items and 611 books; provider-linked user analytics returned 70 games, 34 reading series and 12 completed books, with matching Dashboard/Statistics totals. No production writes, reset, migration, or media-file changes were performed.
- Live Komga connection check returned HTTP 401 with the configured credentials outside the network sandbox. Fresh provider progress and thumbnail fetching therefore remain unverified against the real server; saved credentials must be corrected in Integrations before sync can refresh them.

## v0.2.1 — Steam Fixes & Complete Jellyfin Watch Overhaul (2026-11-28)
- Fixed Steam HTTP 400 root cause (browser autofill on integration fields, missing SteamID64/URL/vanity validation, two-step `GetPlayerSummaries` + `GetOwnedGames` connection testing, server-side OpenID verification, and automatic `playing` status promotion for played Steam games).
- Added Alembic migration `003_jellyfin_overhaul` (`jellyfin_queue_items`, `media_info_json`, episode-level progress, extended Jellyfin metadata).
- Implemented full Watch section (`All Media`, `Continue Watching` via `GetResumeItems`, `Next Up` via `GetNextUp`, `Now Watching` via `GetSessions`, `Recently Watched`, `Watched`, `Unwatched`, `Recently Added`, `Watchlist`, and dynamic video-only Jellyfin Library pages).
- Added authenticated Jellyfin image proxy (`/api/v1/artwork/jellyfin/...`), granular **Diagnose** endpoint, and optional `/api/v1/webhooks/jellyfin` receiver.
- Verified live against user's Steam (`69` games) and Jellyfin (`9` libraries, `42` items, `16` Continue Watching, `1` Next Up) servers; `14/14` pytest tests and frontend build passing.

## v0.2.0 — Personal Production Release (2026-11-28)
- Removed all demo data, demo seeding, and demo login; added Alembic migration `002_v02_production` to clean up legacy demo rows while preserving real user data.
- Enforced single-user architecture (first-launch owner setup, username & password changes in Settings).
- Added dynamic Jellyfin and Komga `ProviderLibrary` discovery powering dynamic Watch & Read sidebars with hide/show and sync toggles.
- Added Jellyfin username/password-to-token exchange and active session monitoring.
- Added Epic Games Legendary JSON / CSV import preview & confirmation with duplicate detection.
- Added Activity CRUD (`POST`/`PATCH`/`DELETE /activity`) with suppression, genuine monthly `CalendarPage`, universal metadata editor, and artwork URL/reset/cache management.
- Expanded Settings (General, Appearance, Sync Controls, Account, Clear All Data with confirmation, About).

## v0.1.0 — Initial Prototype (2026-11-28)
- Initial FastAPI + PostgreSQL + React/TypeScript/Vite prototype with Steam, Jellyfin, Komga adapters, playtime engine, and Docker Compose.


## 2026-11-28 — Epic/homelab backend verification and Android handoff

Implemented and live-verified Epic authentication/import (114 canonical games, 43 with historical playtime, 90 achievement records, 124 acquisition timestamps, 70 cloud-save metadata records). Added fingerprint-pinned read-only HP T630 monitoring, inventory/history/availability and guarded management/terminal APIs. Preserved the existing PostgreSQL data and Komga artwork. Both Windows/Linux backend suites passed 40 tests; web/Compose builds, Nginx validation and restore-tested PostgreSQL migrations passed. Android remains isolated on feature/android-app; API_CONTRACT.md, HANDOFF.md, DEPLOYMENT.md and EPIC_HOMELAB_REPORT.md contain the current interface, evidence and merge gates. No live disruptive server action or final merge was performed.
