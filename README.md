# Nexus — Personal Entertainment & Homelab

Nexus is a self-hosted, single-user platform for **gaming** (Steam, browser-authenticated Epic Games and standalone titles), **watching** (Jellyfin), **reading** (Komga) and **home-server monitoring**. The React website and Capacitor Android application share one FastAPI backend and PostgreSQL database.

Everyday library administration—item editing, metadata overrides, artwork uploads, playtime adjustments, provider connections, library visibility, activity and JSON/CSV exports—is managed through the website. Full PostgreSQL backups use the operator procedure in the deployment guide.

Home Server adds eleven web views for telemetry, multiple hosts, Docker, Compose, system services, storage, network, SMB, SSH, logs and history. Monitoring is read-only by default. Management requires explicit enablement, confirmation, a fresh Nexus password and verified resulting state. Missing provider fields and unobserved time remain unknown; no fictional play sessions or infrastructure data are generated.

The website and Android application share the same API. Preserve Android-specific behavior when modifying shared React files.

## Android download

Get the APK and installation instructions from [Nexus v0.3.0 — Android Preview](https://github.com/Manojreddypalla/Nexus/releases/tag/v0.3.0). The website and Android app connect to the same self-hosted backend. The published APK is a development-signed preview; see the [Android guide](docs/ANDROID.md) for signing, build, and server-connection details.

---

## Quick Start

### Docker Compose (Production / Home Server)

Requires Docker Engine/Desktop with Compose. Images use Python 3.13, Node 22 for the web build, Nginx and PostgreSQL 16. No GPU, Wine or official Epic launcher is required.

```bash
cp .env.example .env
# Configure secrets and database settings before starting.
docker compose up -d --build
```
- Set a strong `NEXUS_SECRET_KEY`, database password and independent Fernet `NEXUS_CREDENTIAL_KEY`. For an existing database, reuse its matching credential key.
- **Web UI**: `http://127.0.0.1:8080` (configurable with `NEXUS_WEB_PORT`)
- **Backend API & OpenAPI Docs**: `http://localhost:8000/docs`
- **Health**: `http://127.0.0.1:8000/health`

Ports bind to loopback by default. Use [Tailscale Serve](docs/TAILSCALE.md) for private access. PostgreSQL persists in `nexus_pgdata`; artwork/backups persist in `storage`. Keep the matching private `.env` with database backups, and do not delete persistent volumes during upgrades. Read [DEPLOYMENT.md](docs/DEPLOYMENT.md) before moving existing data.

### Local Development

Use Python 3.13 and Node 22 or newer. Install `backend/requirements.txt` before running Python. Configure the backend process with the correct host-accessible `DATABASE_URL` (PostgreSQL at 127.0.0.1:5432), matching application/credential keys and writable storage directory. Root Compose `.env` is not automatically loaded when Python runs from `backend`; set the environment explicitly or use a private backend `.env`. Without DATABASE_URL, development falls back to a separate SQLite database.

1. Start PostgreSQL: `docker compose up -d db`
2. Backend:
   ```bash
   cd backend
   python -m alembic upgrade head
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
3. Frontend:
   ```bash
   cd frontend
   npm ci
   npm run dev -- --host 127.0.0.1 --port 5173
   ```

---

## Verification

- Backend: from `backend`, run `python -m pytest -q tests`.
- Web: from `frontend`, run `npm run build`.
- Packaging: run `docker compose config --quiet` and `docker compose build backend frontend`.
- Browser management-flow tests use a disposable database with fake SSH. No live server restart/stop is needed for testing.
- Android APK/device checks remain separate; use a reachable private Nexus URL, since localhost on a phone refers to that phone.

## Documentation

- [Documentation index](docs/README.md) — Reading order for users, operators and developers
- [Home Server web guide](docs/HOMELAB_WEB_GUIDE.md) — Every page, SSH setup, actions, logs/history and troubleshooting
- [API_CONTRACT.md](docs/API_CONTRACT.md) — Authoritative implemented API and shared-client behavior
- [HANDOFF.md](docs/HANDOFF.md) — Integration state, checks and limitations
- [DEPLOYMENT.md](docs/DEPLOYMENT.md) — Persistent storage, encryption keys and Windows-to-Linux migration
- [Epic/homelab verification report](docs/EPIC_HOMELAB_REPORT.md) — Dated live results and resource measurements
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — System architecture & modular monolith design
- [DATABASE.md](docs/DATABASE.md) — Relational schema & ER diagram
- [API.md](docs/API.md) — REST API reference
- [INTEGRATIONS.md](docs/INTEGRATIONS.md) — Steam, Jellyfin, Komga, and Epic Games setup & capabilities
- [DECISIONS.md](docs/DECISIONS.md) — Architectural decision log
- [ROADMAP.md](docs/ROADMAP.md) — Planned product capabilities
- [DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) — Release history & changelog
- [Engineering guide](docs/ENGINEERING.md) — Troubleshooting & engineering invariants
