# NEXUS — Self-Hosted Personal Entertainment Operating System

Nexus is an open-source, self-hosted personal entertainment management platform that consolidates **PC Gaming** (Steam & standalone), **Movies / TV / Anime** (Jellyfin), and **Manga / Comics** (Komga) into a single dark-mode command center.

> Nexus does not replace Jellyfin or Komga as media servers. It communicates with them via their REST APIs while keeping your local edits, ratings, reviews, and playtime adjustments strictly owned by you.

---

## Demo Mode Walkthrough

You can explore Nexus immediately without configuring Steam, Jellyfin, or Komga:

1. Start the backend and frontend (or run `docker compose up -d --build`).
2. Open `http://127.0.0.1:5173/`.
3. Click **Launch Instant Demo Mode** on the sign-in screen.
4. Explore the pre-seeded library:
   - **PC Gaming (11 titles)**: *Red Dead Redemption 2* (demonstrating **215h Steam + 50h manual adjustment = 265h**), *GTA V*, *GTA IV*, *GTA Vice City*, *The Witcher 3*, *Cyberpunk 2077*, *Elden Ring*, *Sekiro*, *Assassin's Creed IV: Black Flag*, *Resident Evil 4*, and *Death Stranding*.
   - **Movies, TV & Anime (9 titles)**: *Interstellar*, *The Dark Knight*, *Dune*, *Blade Runner 2049*, *Breaking Bad*, *Better Call Saul*, *Vinland Saga*, *Frieren*, and *Monster*.
   - **Manga & Comics (11 titles)**: *Vagabond*, *Berserk*, *Vinland Saga*, *The Climber*, *Goodnight Punpun*, *Mushishi*, *Monster*, *Yokohama Kaidashi Kikou*, *Batman*, *The Flash*, and *Green Lantern*.
   - **Mixed-Media Collections**: *Rockstar Games*, *Soulslike Games*, *Christopher Nolan Movies*, *Samurai Stories*, *Favorite Manga*, and *Entertainment Backlog*.
5. Try these workflows in Demo Mode:
   - Press `Ctrl+K` anywhere to open the **Command Palette** and jump to any title or page.
   - Right-click any media card for quick actions (Favorite, Mark Completed, Archive).
   - Open *Red Dead Redemption 2* to test the **Start/Stop Session Timer**, **Historical Playtime Adjustments**, **Metadata Overrides**, and **Drag-and-Drop Cover Upload**.
   - Visit **Settings** (`/system/settings`) to **Seed** or **Clear** demo data at any time.

---

## Quick Start

### Option 1: Docker Compose (Recommended for Self-Hosting)
```bash
cp .env.example .env
# Edit .env and set a strong NEXUS_SECRET_KEY
docker compose up -d --build
```
- Web UI: `http://localhost:3000`
- Backend API & OpenAPI Docs: `http://localhost:8000/docs`

### Option 2: Local Development
**Backend**
```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Frontend**
```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

---

## Documentation Index
- [AGENT.md](AGENT.md) — Troubleshooting guide, architecture invariants, and conventions for AI agents & contributors.
- [PROGRESS.md](PROGRESS.md) — Current implementation status across Phases 1–4 and test coverage.
- [TECH_STACK.md](TECH_STACK.md) — Exact versions and rationale for every technology choice.
- [docs/architecture.md](docs/architecture.md) — System design and data ownership principles.
