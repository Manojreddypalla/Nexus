# Nexus Architecture & Design

## Overview

Nexus is a modular monolithic personal entertainment operating system built with:
- **Frontend**: React, TypeScript, Vite, Tailwind CSS, Lucide Icons, Recharts, TanStack Query.
- **Backend**: Python, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, HTTPX.
- **Database**: PostgreSQL (with SQLite support for local development/testing).
- **Storage**: Persistent local filesystem for uploaded artwork, icons, banners, and backups.

## Core Principles

1. **Data Ownership**: Imported provider metadata (`ImportedMetadata`) is strictly separated from user edits (`MetadataOverrides`), personal ratings, reviews, and manual playtime/progress adjustments. Syncing never overwrites local user edits.
2. **Playtime Accounting**: All durations are stored as integer seconds. Nexus tracks `steam_imported_seconds`, `manual_sessions_seconds`, `adjustment_seconds`, and optional `display_override_seconds`, flagging potential overlap with Steam rather than silently double-counting.
3. **Read-Only External Providers**: Jellyfin and Komga integrations are read-only in v1. Steam uses OpenID + Web API (`IPlayerService`, `ISteamUser`, `ISteamUserStats`).
4. **Honest Analytics**: Never fabricates historical timestamps for aggregate provider totals. Distinguishes measured durations, runtime estimates, and imported lifetime totals.
