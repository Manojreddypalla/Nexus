# API.md — Nexus v0.2 REST API Reference

Base URL: `/api/v1` (Interactive OpenAPI docs at `/docs`). All endpoints except `/auth/status`, `/auth/register`, `/auth/login`, and `/health` require `Authorization: Bearer <token>`.

## Authentication (`/auth`)
- `GET /auth/status` — Check if the single owner account has been configured.
- `POST /auth/register` — First-launch owner account setup (returns `403` once configured).
- `POST /auth/login` — Authenticate and receive JWT.
- `GET /auth/me`, `PATCH /auth/me`, `POST /auth/change-password` — Manage owner profile & password.

## Library & Universal Metadata (`/library`, `/artwork`)
- `GET /library` — Filterable/sortable/paginated library (`media_type`, `provider_library_id`, `status`, `favorite`, `archived_only`, `search`).
- `POST /library`, `GET /library/{id}`, `PATCH /library/{id}`, `DELETE /library/{id}?suppress=true`.
- `POST /library/{id}/restore-field?field_name=...` — Restore an overridden field to provider metadata.
- `POST /artwork/upload/{id}`, `POST /artwork/url/{id}`, `POST /artwork/reset/{id}`, `DELETE /artwork/{artwork_id}`.

## Gaming & Playtime (`/games`)
- `POST /games/{id}/sessions/start`, `POST /games/{id}/sessions/{sid}/stop`
- `POST /games/{id}/sessions`, `PATCH /games/{id}/sessions/{sid}`, `DELETE /games/{id}/sessions/{sid}`
- `POST /games/{id}/adjustments`, `PUT /games/{id}/playtime-override`

## Providers & Dynamic Libraries (`/providers`)
- `POST /providers`, `POST /providers/test-draft`, `PATCH /providers/{id}`, `DELETE /providers/{id}`
- `POST /providers/{id}/test`, `POST /providers/{id}/diagnose`, `POST /providers/{id}/sync`, `POST /providers/{id}/disconnect`, `POST /providers/{id}/clear-data`
- `GET /providers/libraries?provider_type=...&video_only=...`, `PATCH /providers/libraries/{lib_id}`
- `POST /providers/jellyfin/auth-token`, `GET /providers/jellyfin/active-sessions`, `POST /providers/webhooks/jellyfin`
- `GET /providers/steam/openid-url`, `GET /providers/steam/openid-extract`, `POST /providers/steam/openid-verify`

## Watch (`/watch`) & Proxied Artwork
- `GET /watch/all-media` — Filterable/sortable Watch catalog (`library_id`, `media_type`, `watched_status`, `in_watchlist`, `sort_by`, etc.).
- `GET /watch/continue-watching`, `GET /watch/next-up`, `POST /watch/refresh-queues` — Jellyfin Resume & Next Up queues.
- `GET /watch/now-watching` — Live Jellyfin `/Sessions` active playback.
- `GET /watch/recently-watched`, `GET /watch/recently-added`, `GET /watch/library/{lib_id}`, `PUT /watch/{item_id}/watchlist`.
- `GET /artwork/jellyfin/{conn_id}/{jf_item_id}` — Authenticated server-side image proxy (tokens never exposed to browser).

### Reading

- `GET /read/libraries` — Komga libraries for the authenticated owner; these are filters rather than navigation entries.
- `GET /read/series` — Unified series catalog. Supports `category`, `provider_library_id`, `media_type`, `genre`, `status`, `favorite`, `search`, `sort_by`, `sort_dir`, `limit` and `offset`. Returns `total`, `items`, and genre choices across matching series. Reading progress distinguishes `unread` from `unknown`; `unread_books` excludes partially read and unknown books.
- `GET /read/continue?limit=24` — Shared Dashboard/Read continuation data, including partial versus next-unread book, current page, total pages, last read, `reader_url` and `external_url`.
- `POST /read/series/{item_id}/reading-list` — Body: `{"in_reading_list": true}`. Returns `id`, unchanged personal `status`, and `in_reading_list`. Membership is independent of reading status and survives provider synchronization.
- `GET /artwork/komga/{conn_id}/{resource}/{external_id}` — Provider-authenticated thumbnail proxy; `resource` is `series` or `books`. Provider credentials remain on the backend.

## Activity, Calendar & Analytics (`/activity`, `/calendar`, `/analytics`)
- `GET /activity`, `POST /activity`, `PATCH /activity/{id}`, `DELETE /activity/{id}`
- `GET /calendar?year=...&month=...&media_category=...`
- `GET /analytics/dashboard`, `GET /analytics/overview`

## System, Epic Import & Backups (`/system`)
- `GET /system/preferences`, `PATCH /system/preferences`
- `POST /system/sync-all`, `POST /system/pause-all`, `POST /system/cache/clear-artwork`, `POST /system/clear-all-data`
- `POST /system/import/epic/preview`, `POST /system/import/epic/confirm`
- `GET /system/export/json`, `GET /system/export/csv`, `POST /system/import/json`, `GET /system/about`
