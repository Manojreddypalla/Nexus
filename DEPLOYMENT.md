# Nexus Production Deployment Guide (`v0.3`)

## Stack

- **PostgreSQL 16** (`nexus-db`, persistent volume `nexus_pgdata`)
- **FastAPI Backend** (`nexus-backend`, port `8000`, persistent `./storage` volume for artwork)
- **Nginx + React Frontend** (`nexus-frontend`, port `8080:80` by default, configurable via `NEXUS_WEB_PORT`)

## Important: Preserving Existing Data

Your existing PostgreSQL volume (`nexus_pgdata`) holds your live Steam, Jellyfin, Komga, and personal activity data.
- **Never** run `docker compose down -v` (which deletes volumes).
- Always run `docker compose up -d --build` to rebuild and restart containers while keeping `nexus_pgdata` and `./storage` intact.

## Production Environment Variables (`.env`)

Create or update `.env` alongside `docker-compose.yml`:
```env
POSTGRES_USER=nexus
POSTGRES_PASSWORD=nexus_password
POSTGRES_DB=nexus
NEXUS_SECRET_KEY=<strong-random-hex-secret>
NEXUS_CREDENTIAL_KEY=<fernet-key-if-used>
NEXUS_WEB_PORT=8080
```

## Database Migrations

```powershell
docker compose exec backend alembic upgrade head
```

## Health Verification

```powershell
curl http://127.0.0.1:8000/health
```
Expected response: `{"status":"ok","service":"nexus-backend","version":"0.1.0"}`.
