# AGENT.md — Troubleshooting & Engineering Guide for Future Agents

This file documents the project's architecture invariants, known Windows/sandbox gotchas, and debugging tips so future agents and contributors can extend Nexus safely without hitting solved traps.

---

## 1. Repository Layout

```text
nexus/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (HTTP layer only; keep business logic in services/)
│   │   ├── core/           # config.py, database.py, security.py
│   │   ├── jobs/           # Background asyncio sync scheduler
│   │   ├── models/         # SQLAlchemy 2.0 ORM models (core, gaming, watching, reading, infrastructure)
│   │   ├── providers/      # BaseProvider, SteamProvider, JellyfinProvider, KomgaProvider
│   │   └── services/       # playtime_service, activity_service, artwork_service, sync_service, demo_service
│   ├── migrations/         # Alembic migrations
│   └── tests/              # pytest suite (test_nexus.py)
├── frontend/
│   └── src/
│       ├── components/     # Layout, CommandPalette, MediaCard
│       ├── lib/            # api.ts, format.ts
│       └── pages/          # Home, Library, MediaDetail, Activity, Analytics, Collections, Integrations, Servers, System
├── desktop-agent/          # Phase 4 Windows system-tray companion stub
├── docs/                   # Architecture notes
└── storage/artwork/        # Persistent uploaded artwork directory
```

---

## 2. Critical Engineering Invariants (Do Not Break)

1. **Flush Before Aggregate Queries (`autoflush=False`)**:
   - `SessionLocal` in `backend/app/core/database.py` uses `autoflush=False`.
   - Whenever you insert, update, or delete a `GamingSession` or `PlaytimeAdjustment`, you **must** call `db.flush()` before calling `recalculate_game_playtime(db, game)` (which runs `SELECT SUM(...)` queries). Otherwise the aggregate query reads stale state.
2. **One-to-One SQLAlchemy Backrefs**:
   - Use `backref=backref("game_detail", uselist=False)` (not a plain string `backref="game_detail"`), otherwise SQLAlchemy returns an `InstrumentedList` instead of a scalar model instance.
3. **Persist `SynchronizationJob` Before Running Sync**:
   - In `backend/app/services/sync_service.py`, `job` is committed (`status="running"`) **before** `fetch_library()` runs. If `fetch_library()` raises and `db.rollback()` executes, the `job` row remains in the DB so the `except` block can re-fetch it and record `status="failed"` + sanitized error logs.
4. **Never Overwrite User Ownership Data on Sync**:
   - `run_provider_sync` checks `MetadataOverride` before updating `title`, `description`, `genres`, or `release_date`.
   - Local `Artwork` (`source="local_upload"`) is never replaced by `provider_url` artwork.
   - `Game.adjustment_seconds`, `Game.manual_sessions_seconds`, `Rating`, and `Review` are never modified by Steam sync.
   - `JSON`/`CSV` exports in `backend/app/api/system.py` must **never** include `encrypted_credentials`, API keys, or tokens.
5. **All Durations Are Integer Seconds**:
   - Playtime, watch runtime, and session durations are stored internally as integer `seconds` (never float hours).

---

## 3. Known Windows & Sandbox Troubleshooting

### A. `pytest` Hangs on `TestClient(app)` in Restricted Network Sandboxes
- **Symptom**: `TestClient(app)` hangs indefinitely during `socket._fallback_socketpair` / `ProactorEventLoop._make_self_pipe`.
- **Cause**: On Windows, Python's `asyncio` event loop creates a localhost loopback socketpair for its internal self-pipe, which fails or blocks if loopback sockets are restricted by a sandbox.
- **Fix**: Run `pytest` outside the network sandbox (`BypassSandbox: true` when using agent tooling):
  ```powershell
  Set-Location D:\Projects\nexus\backend
  python -m pytest -v tests/test_nexus.py
  ```

### B. `tsc -b` or `vite build` Fails with `EPERM: operation not permitted`
- **Symptom**: `error TS5033: Could not write file '.../tsconfig.tsbuildinfo': EPERM` or `EPERM: operation not permitted, mkdir '.../node_modules/.vite-temp'`.
- **Fix**:
  - `package.json` uses `"build": "tsc --noEmit && vite build"` (avoids `.tsbuildinfo` write).
  - If `vite build` hits transient `EPERM` on `mkdir` in a Windows sandbox, re-run or run outside the sandbox.

### C. Running Live Dev Servers on Windows
- Servers started inside a restricted sandbox are not reachable from the host browser. Always launch `uvicorn` and `vite` with `BypassSandbox: true` (or directly in your terminal) when testing in a browser:
  - Backend: `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
  - Frontend: `npm run dev -- --host 127.0.0.1 --port 5173`

### D. `alembic` vs `Base.metadata.create_all`
- `app/main.py` runs `Base.metadata.create_all(bind=engine)` on startup for zero-friction local SQLite dev, while `Dockerfile` runs `alembic upgrade head && uvicorn ...`.
- When adding new tables or columns for production PostgreSQL deployments, generate a new Alembic revision in `backend/migrations/versions/`.

---

## 4. Verification Checklist Before Finishing Any Change

1. **Backend**:
   ```powershell
   cd D:\Projects\nexus\backend
   python -m pytest -v tests/test_nexus.py
   ```
2. **Frontend**:
   ```powershell
   cd D:\Projects\nexus\frontend
   npm run build
   ```
3. **API Contract**: Check `http://127.0.0.1:8000/docs` if new routes or schemas were added.
