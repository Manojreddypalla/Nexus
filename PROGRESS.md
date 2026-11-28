# PROGRESS.md — Nexus Implementation Status

Last updated: **2026-11-28**

---

## Summary
Phases 1, 2, and 3 of the Nexus prototype are **implemented and verified** (8/8 backend pytest suites passing, TypeScript + Vite production build passing). Phase 4 items remain intentionally stubbed/deferred as planned.

---

## Phase 1 — Core Functional Prototype ✅
- [x] Modular monolithic repository structure (`frontend/`, `backend/`, `desktop-agent/`, `docs/`, `storage/`).
- [x] Normalized SQLAlchemy 2.0 schema + Alembic initial migration (`001_initial_schema.py`).
- [x] Local user authentication (Argon2 hashing, JWT bearer tokens, `/auth/register`, `/auth/login`, `/auth/demo-login`).
- [x] Dark-mode React application shell with collapsible sidebar covering Overview, Gaming, Watch, Read, Personal, and System sections.
- [x] Customizable Home Dashboard with Gaming, Jellyfin, Komga, and Combined widgets + widget visibility toggles.
- [x] Unified Library views (`grid`, `list`, `compact` modes, card size selector, search, sort, right-click context menu, skeleton loading).
- [x] Manual media creation, inline metadata editing with `MetadataOverride` tracking, and field-level restoration.
- [x] Pillow-validated artwork upload & drag-and-drop cover replacement + fullscreen preview.
- [x] Playtime accounting engine (Steam imported, manual/timer sessions, historical adjustments, display overrides, overlap flagging).
- [x] Mixed-media Collections, personal ratings, and reviews.
- [x] Full Demo Mode seeder (31 titles across games, movies, TV, anime, manga, comics + collections + activity).

## Phase 2 — Real Provider Integrations ✅
- [x] `BaseProvider` capability-based abstraction (`backend/app/providers/base.py`).
- [x] `SteamProvider` (OpenID URL builder, `GetPlayerSummaries`, `GetOwnedGames`, `GetRecentlyPlayedGames`, `GetPlayerAchievements`, private-profile error handling).
- [x] `JellyfinProvider` (API key/token auth, libraries, paginated Movies/Series, playback progress, read-only).
- [x] `KomgaProvider` (API key / Basic auth, libraries, paginated series & books hierarchy, reading progress, read-only).
- [x] Idempotent, transactional `run_provider_sync` preserving local overrides, custom artwork, and playtime adjustments.
- [x] Background sync scheduler (`backend/app/jobs/sync_scheduler.py`) and sanitized sync job logs.
- [x] Server Management page with API health checks (`online`/`offline`/`degraded`, latency) and custom service shortcuts.

## Phase 3 — Analytics, Search & Deployment ✅
- [x] Unified Activity Timeline with provenance tags (`measured`, `imported`, `manual`, `estimated`) and `dedup_key` deduplication.
- [x] Analytics & Statistics dashboard (Recharts monthly breakdown, top genres, session stats, activity heatmap).
- [x] Global `Ctrl+K` Command Palette & search.
- [x] JSON/CSV Export (strictly excluding credentials/API keys) and JSON Import.
- [x] Theme accent customization and app name personalization.
- [x] Dockerfiles + `docker-compose.yml` (PostgreSQL 16 + FastAPI + Nginx/React).
- [x] Automated `pytest` suite (`backend/tests/test_nexus.py` — 8/8 passing with mocked HTTPX provider transports).

## Phase 4 — Future Roadmap (Deferred / Planned)
- [ ] Windows Desktop Companion (`desktop-agent/`): `psutil` process watcher, idle detection, system tray, offline sync queue.
- [ ] Server hardware monitoring agent (CPU, RAM, disk, Docker health).
- [ ] Integrated native manga reader (single/double page, RTL, vertical scroll, preloading).
- [ ] Integrated video playback.
- [ ] Natural-language / AI recommendations.
- [ ] Live end-to-end verification against real user Steam, Jellyfin, and Komga server instances.
