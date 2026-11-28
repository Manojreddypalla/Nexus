# Nexus system architecture

Nexus uses a **modular monolithic architecture** designed for single-user self-hosting on a personal server (Docker Compose: PostgreSQL 16 + FastAPI + React/Nginx).

## Layers
1. **API Layer (`backend/app/api/`)**: Thin FastAPI routers handling HTTP validation, authentication (`get_current_user`), and serialization. Business logic lives in `services/`.
2. **Service Layer (`backend/app/services/`)**:
   - `playtime_service.py`: Integer-second playtime accounting (`steam_playtime_seconds`, `manual_sessions_seconds`, `adjustment_seconds`, `display_override_seconds`, overlap detection).
   - `sync_service.py`: Transactional, idempotent provider synchronization with `MetadataOverride` and `SuppressedLibraryItem` protection.
   - `activity_service.py`: Deduplicated unified activity recording respecting `SuppressedActivityEvent`.
   - `artwork_service.py`: Pillow-validated image uploads stored in `storage/artwork/`.
3. **Provider Adapters (`backend/app/providers/`)**:
   - `SteamProvider`, `EpicProvider`, `JellyfinProvider`, and `KomgaProvider` inherit `BaseProvider` with explicit capability sets. Provider credentials remain encrypted on the backend.
4. **Background Scheduler (`backend/app/jobs/sync_scheduler.py`)**:
   - Runs in FastAPI's lifespan independently of browser sessions, with per-connection overlap locks and exponential backoff on failures.
   - A separate homelab loop collects timestamped host telemetry and application availability using pinned SSH connections and bounded polling.
5. **Frontend (`frontend/src/`)**:
   - React 18 + TypeScript + Vite + Tailwind CSS + TanStack Query + Recharts.
   - Dynamic Watch & Read sidebars populated from `GET /api/v1/providers/libraries`.

## Core Principles

1. **Data Ownership**: Imported provider metadata (`ImportedMetadata`) is strictly separated from user edits (`MetadataOverrides`), personal ratings, reviews, and manual playtime/progress adjustments. Syncing never overwrites local user edits.
2. **Playtime Accounting**: All durations are stored as integer seconds. Nexus tracks `steam_imported_seconds`, `manual_sessions_seconds`, `adjustment_seconds`, and optional `display_override_seconds`, flagging potential overlap with Steam rather than silently double-counting.
3. **Read-Only External Providers**: Jellyfin and Komga integrations are read-only in v1. Steam uses OpenID + Web API (`IPlayerService`, `ISteamUser`, `ISteamUserStats`).
4. **Honest Analytics**: Never fabricates historical timestamps for aggregate provider totals. Distinguishes measured durations, runtime estimates, and imported lifetime totals.
