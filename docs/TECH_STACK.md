# TECH_STACK.md — Technology Stack, Exact Versions & Rationale

Every version listed below reflects the exact verified runtime/installed version in this workspace (`2026-11-28`).

---

## Backend (Python 3.13.12)

| Technology | Exact Version | Why It Was Chosen |
| :--- | :--- | :--- |
| **Python** | `3.13.12` | Clean ecosystem for REST APIs, async HTTP clients, data processing, and future desktop agent sharing. |
| **FastAPI** | `0.165.0` | High-performance async/sync REST framework with automatic OpenAPI (`/docs`) generation and Pydantic validation. |
| **Uvicorn** | `0.41.0` | Lightweight ASGI server for running FastAPI in development and Docker production containers. |
| **SQLAlchemy** | `2.0.50` | Mature ORM with typed `Mapped` columns, supporting both PostgreSQL in production and SQLite in local dev/tests. |
| **Alembic** | `1.20.1` | Standard schema migration tool paired with SQLAlchemy for safe, versioned database upgrades. |
| **Pydantic** | `2.12.5` | Strict request/response validation, serialization, and environment config management (`pydantic-settings`). |
| **HTTPX** | `0.28.1` | Modern async HTTP client with explicit timeouts and `MockTransport` support for testing Steam, Jellyfin, and Komga APIs without live servers. |
| **Argon2 (`argon2-cffi`)** | `25.1.0` | OWASP-recommended memory-hard password hashing; avoids Python 3.13 `passlib`/`bcrypt` compatibility quirks. |
| **PyJWT** | `2.11.0` | Clean, minimal HS256 JWT token signing and verification for authenticated API sessions. |
| **Cryptography** | `46.0.5` | Provides `Fernet` symmetric encryption for storing provider API keys/tokens encrypted at rest in the database. |
| **Pillow** | `13.0.0` | Validates uploaded artwork files (verifying actual image headers/formats) before writing to `storage/artwork/`. |
| **Pytest** | `9.2.0` | Fast, expressive test runner for API, sync idempotency, playtime math, and persistence tests. |
| **pytest-asyncio** | `1.5.0` | Enables async unit/integration tests for `SteamProvider`, `JellyfinProvider`, and `KomgaProvider`. |

---

## Frontend (Node.js v25.6.1 / npm 11.13.0)

| Technology | Exact Version | Why It Was Chosen |
| :--- | :--- | :--- |
| **React** | `18.3.1` | Component-driven UI library with broad ecosystem compatibility (including Recharts and TanStack Query). |
| **TypeScript** | `5.9.3` | Static type safety across API responses, media models, and UI components. |
| **Vite** | `6.4.6` | Sub-second dev HMR, native `/api` dev proxy to FastAPI, and fast production bundling. |
| **Tailwind CSS** | `3.4.19` | Utility-first styling ideal for dark-mode cinematic layouts, responsive grids, and CSS-variable accent theming. |
| **TanStack Query** | `5.108.4` | Declarative server-state caching, automatic background refetching, and instant query invalidation after mutations. |
| **React Router DOM** | `7.18.7` | Client-side routing for all Overview, Gaming, Watch, Read, Personal, System, and Media Detail views. |
| **Recharts** | `2.15.4` | Composable React charts for dashboard hours-by-medium and monthly entertainment breakdowns. |
| **Lucide React** | `0.468.0` | Crisp, consistent iconography matching modern linear/desktop entertainment apps. |

---

## Database, Storage & Infrastructure

| Component | Version / Spec | Why It Was Chosen |
| :--- | :--- | :--- |
| **PostgreSQL** | `16-alpine` (Docker) | Reliable relational database with strong transactional guarantees, JSON support, and foreign-key integrity. |
| **SQLite** | Built-in (Dev/Test fallback) | Zero-setup local development and isolated file-based persistence testing. |
| **Local Filesystem** | `./storage/artwork` | Simple, persistent, self-hosted storage for uploaded covers, banners, and backups without S3/MinIO overhead. |
| **Docker & Compose** | `28.5.1` | Single-command deployment (`db` + `backend` + `frontend` Nginx proxy) without Kubernetes or Redis complexity. |
