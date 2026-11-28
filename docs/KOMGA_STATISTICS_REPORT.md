# Komga and Statistics engineering report

Date: 2026-11-28. This report distinguishes changes already present in the resumed working tree from work completed during this session. Existing unrelated working-tree changes were preserved.

## Statistics failure and repair

The earlier opening failure was a frontend/API contract mismatch: `game_status_distribution` was returned as a dictionary, but the Statistics component called `.map()` on it. The route and sidebar link already existed. The resumed code already contained the array response (`[{status, count}]`), frontend array guards, fetch error/Retry state, four tabs, and error boundaries. Those changes were retained and verified. Widget error boundaries now also offer Retry.

Statistics was exercised through its sidebar link, direct URL and page refresh in a temporary empty instance. Overview, Gaming, Watching and Reading rendered without providers, sessions, ratings or media. No browser console errors were returned by the available browser logging tool during these checks. A read-only call to the updated analytics service also succeeded against the existing PostgreSQL data.

## Changes completed during this session

- Metadata editing sends changed fields only, preventing unrelated saves from establishing a status override. `unspecified` means Previously Played only for games with actual positive playtime. Other media retain a neutral label. Status sorting is implemented in the backend with active/completed/historical/unplayed ordering. The existing played-only filter already used effective playtime and was verified.
- Reading List membership is independent of status and is stored in existing `LibraryItem.custom_fields`. Adding or removing membership preserves current reading state. Legacy `plan_to_read` entries remain discoverable until explicitly removed.
- Shared per-book reading calculations are used by unified reading pages, Dashboard, Statistics and item summaries. They honor local page/completion overrides, distinguish known unread from missing progress, and report unknown book counts. Completion means all currently available books, independently of publication status.
- Continue Reading excludes completed series, selects a partial book (favoring the latest provider activity), and otherwise selects a known unread book after progress. Optional Komga On Deck discovery informs the next-book selection. Home and Read reuse the same backend computation. Reader and series URLs point to Komga rather than local relative `/series/...` paths.
- Komga book fetching uses `POST /api/v1/books/list`, with legacy series-books fallback on 404/405. Non-successful book requests abort the transaction instead of silently returning partial results. Creation dates, author/artist metadata and updated book ordering/covers are synchronized while personal overrides are retained.
- Connection checks retrieve `/api/v2/users/me` where supported and return identity verification details. A successful sync pins the verified provider user in connection configuration; a later mismatched account is rejected. Older servers lacking that endpoint are explicitly unverified.
- Komga artwork has a server-side thumbnail proxy so browser image requests can use stored provider authentication without exposing credentials. Existing manual artwork remains protected by the sync rules.
- Genre filter options span all matching series rather than only the current page. Navigating between reading categories resets page/sort state. Reading mutations invalidate shared cached queries.
- Activity classification is shared across Dashboard charts, Statistics and Calendar, including manual activity linked to media. Sub-minute activity is aggregated without rounding every event to zero. Gaming session statistics respect the selected date range; library and lifetime totals are labeled separately.
- Continue Watching count uses the complete persisted resume queue rather than the six-item dashboard preview. An estimated-only watch history no longer reports measured duration as zero. Most Watched Genres counts media with recorded viewing progress; Favorite Authors uses favorite reading series.
- Heatmap cells distinguish empty dates outside the owner's known tracking history, retain imported dated activity, and support widget retry. The year grid remains seven rows with calendar week columns.

## Navigation and pages

The fixed Read navigation already present was retained and verified: All Books, Continue Reading, Recently Read, Currently Reading, Completed, Unread, Recently Added, Reading List. Provider library records are retained and used as an All Books filter; new libraries do not add Read sidebar entries. The unified series page has grid/list views, search, format/library/genre/status/favorite filters, six sorting options and pagination. Existing item detail editing, reviews, notes, favorites and collections remain in place.

## Database preservation

No production schema migration, reset, cleanup or write was performed. Existing custom fields support the additional personal/provider metadata, so no new migration is required. Provider media files were not modified. Tests used isolated SQLite databases. The browser test used a temporary empty database with a test-only login and no media; its server was stopped after QA.

Read-only PostgreSQL audit: 2 user records, 147 library items and 611 books. Analytics for the user linked to the real Komga connection returned 70 games, 40 movies, 34 reading series, 611 total books and 12 completed books. Dashboard and Statistics agreed on completed books, and the game-status response was an array. The second, empty user record was left untouched.

## Verification

- Backend: `python -m pytest -q tests/test_nexus.py` — 21 tests passed, including Steam/Jellyfin integration regressions, empty Statistics, reading filters/membership/unknown progress, aggregate consistency, short-duration aggregation, status sorting, Komga current/legacy API behavior, On Deck selection, account mismatch, duplicate prevention and preservation of manual metadata.
- Frontend: `npm run build` — TypeScript and Vite production build passed. Vite reports an existing bundle-size warning; this is not a build failure.
- Browser: temporary empty-instance login, direct `/statistics`, refresh, sidebar navigation from Home, all four Statistics tabs, empty reading library, phone and tablet viewport inspection. This is browser responsive QA, not a compiled Android APK or physical-device test.
- Diff whitespace check performed; repository warnings about existing Git safe-directory configuration are unrelated to the application.

## Live limitations and next action

The configured real Komga server returned **HTTP 401** during a read-only connection check, including a retry outside the network sandbox. Credentials were not changed. Correct them in Integrations, verify the intended Komga account, then synchronize to refresh progress, author/creation metadata, On Deck information and authenticated artwork URLs. Fresh progress, thumbnails and reader launch could not be verified on that real server. Existing synchronized data remains available for analytics.

Steam and Jellyfin regression tests passed; no fresh live Steam/Jellyfin sync was performed. No Docker deployment or native Android APK build was performed. Very large libraries still require loading matching series for Python-side filtering/sorting; returned pages are paginated, but database-side aggregation would be a future scalability improvement. Tracking history uses owner creation as a conservative boundary and preserves any earlier actual dated events; it cannot reconstruct missing historical sessions. Imported lifetime hours and Komga page progress do not create fictional duration records.

## Files touched in this session

- `backend/app/api/analytics.py`, `artwork.py`, `library.py`, `read.py`
- `backend/app/analytics/service.py`
- `backend/app/providers/komga.py`
- `backend/app/services/activity_service.py`, `reading_service.py`, `sync_service.py`
- `backend/tests/test_nexus.py`, `ui_smoke_server.py`
- `frontend/src/components/MediaCard.tsx`
- `frontend/src/lib/format.ts`
- `frontend/src/pages/AnalyticsPage.tsx`, `LibraryPage.tsx`, `MediaDetailPage.tsx`, `ReadPages.tsx`
- `API.md`, `DEVELOPMENT_LOG.md`, `ISSUES.md`, and this report

## Provider references

Implementation was checked against the official [Komga API authentication reference](https://komga.org/docs/openapi/komga-api/), [current user endpoint](https://komga.org/docs/openapi/get-current-user/), [On Deck endpoint](https://komga.org/docs/openapi/get-books-on-deck/) and [OpenAPI schema](https://github.com/gotson/komga/blob/master/komga/docs/openapi.json). The [legacy series-books endpoint](https://komga.org/docs/openapi/get-books-by-series-id/) is documented as deprecated; it is retained only as a compatibility fallback.


## Follow-up SSH inspection and authentication correction

On 2026-11-28 the user authorized SSH inspection of 192.168.1.96 as honey. All remote inspection was read-only; no container restart, library scan, configuration edit or database update was performed.

- Komga 1.26.3 is running on port 25600. Root HTTP response is 200. Docker reports running, no OOM kill, no state error and restart count zero for the current start. System has about 161 GiB free disk and 10 GiB available RAM.
- Komga scan logs at 2026-11-28 13:54 UTC (19:24 IST) contain `DirectoryNotFoundException: Folder is not accessible` for the /SANJI/Manga library paths. All 21 libraries still have an UNAVAILABLE_DATE in Komga's database. Existing log records indicate earlier unavailable state as well; the exact first storage failure was not established.
- At inspection all 21 library directories were visible inside the container and five sampled book files were readable. Book and series rows marked deleted both numbered zero. Komga retains 34 series and 611 books.
- SANJI and ZORO use host automounts. Host reboots at approximately 20:24 and 21:02 IST and clean Komga shutdown/start sequences were observed. This does not by itself establish what caused the earlier inaccessible paths. Libraries have startup scanning disabled and a six-hour scan interval, so availability flags can remain stale after paths recover. The next appropriate repair is a normal library rescan after verifying the mounted storage; it was not triggered during the read-only inspection.
- Correction to the original live-auth limitation: the initial audit used the repository .env secret, while the stored credentials decrypt using the development configuration. Decryption failure returned an empty credential set, producing HTTP 401. With the matching configuration, the existing API key is accepted, current user identity verifies, and read-only provider fetch returns 21 libraries, 34 series and 611 books with progress available for all 611. No password/key change is needed for that configuration.
