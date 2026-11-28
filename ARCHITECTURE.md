# ARCHITECTURE.md — Nexus v0.2 System Architecture

Nexus uses a **modular monolithic architecture** designed for single-user self-hosting on a personal server (Docker Compose: PostgreSQL 16 + FastAPI + React/Nginx).

## Layers
1. **API Layer (`backend/app/api/`)**: Thin FastAPI routers handling HTTP validation, authentication (`get_current_user`), and serialization. Business logic lives in `services/`.
2. **Service Layer (`backend/app/services/`)**:
   - `playtime_service.py`: Integer-second playtime accounting (`steam_playtime_seconds`, `manual_sessions_seconds`, `adjustment_seconds`, `display_override_seconds`, overlap detection).
   - `sync_service.py`: Transactional, idempotent provider synchronization with `MetadataOverride` and `SuppressedLibraryItem` protection.
   - `activity_service.py`: Deduplicated unified activity recording respecting `SuppressedActivityEvent`.
   - `artwork_service.py`: Pillow-validated image uploads stored in `storage/artwork/`.
3. **Provider Adapters (`backend/app/providers/`)**:
   - `SteamProvider`, `JellyfinProvider`, `KomgaProvider` inheriting `BaseProvider` with explicit capability sets.
4. **Background Scheduler (`backend/app/jobs/sync_scheduler.py`)**:
   - Runs in FastAPI's lifespan independently of browser sessions, with per-connection overlap locks and exponential backoff on failures.
5. **Frontend (`frontend/src/`)**:
   - React 18 + TypeScript + Vite + Tailwind CSS + TanStack Query + Recharts.
   - Dynamic Watch & Read sidebars populated from `GET /api/v1/providers/libraries`.
