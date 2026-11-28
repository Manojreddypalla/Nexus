# NEXUS v0.2 — Personal Entertainment Operating System

Nexus is a self-hosted, single-user personal entertainment management platform consolidating **PC Gaming** (Steam, Epic Games import, standalone/DRM-free), **Movies / TV / Anime** (Jellyfin), and **Manga / Comics / Books** (Komga) into a unified web interface.

All everyday administration—adding/editing items, metadata overrides, artwork uploads, playtime adjustments, provider credentials, dynamic library visibility, activity editing, and backups—is managed directly through the Nexus website.

---

## Quick Start

### Docker Compose (Production / Home Server)
```bash
cp .env.example .env
# Set a strong NEXUS_SECRET_KEY in .env
docker compose up -d --build
```
- **Web UI**: `http://localhost:3000`
- **Backend API & OpenAPI Docs**: `http://localhost:8000/docs`

### Local Development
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
   npm install
   npm run dev -- --host 127.0.0.1 --port 5173
   ```

---

## Documentation
- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture & modular monolith design
- [DATABASE.md](DATABASE.md) — Relational schema & ER diagram
- [API.md](API.md) — REST API reference
- [INTEGRATIONS.md](INTEGRATIONS.md) — Steam, Jellyfin, Komga, and Epic Games setup & capabilities
- [DECISIONS.md](DECISIONS.md) — Architectural decision log
- [ROADMAP.md](ROADMAP.md) — Future Phase 4 & local AI agent architecture
- [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) — Release history & changelog
- [AGENT.md](AGENT.md) — Troubleshooting & engineering invariants
