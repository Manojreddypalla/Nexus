# DATABASE.md — Nexus v0.2 Database Schema

Nexus uses **PostgreSQL 16** (with SQLite support for isolated tests) managed via SQLAlchemy 2.0 and Alembic migrations (`001_initial`, `002_v02_production`, `003_jellyfin_overhaul`).

## Entity Relationship Diagram

```mermaid
erDiagram
    users ||--|| user_preferences : has
    users ||--o{ provider_connections : owns
    users ||--o{ library_items : owns
    users ||--o{ collections : owns
    users ||--o{ activity_events : records
    provider_connections ||--o{ provider_libraries : discovers
    provider_connections ||--o{ external_identifiers : maps
    provider_connections ||--o{ synchronization_jobs : runs
    provider_libraries ||--o{ library_items : groups
    library_items ||--o{ external_identifiers : linked_to
    library_items ||--o{ imported_metadata : stores
    library_items ||--o{ metadata_overrides : protects
    library_items ||--o{ artwork : displays
    library_items ||--o| games : extends
    library_items ||--o| movies : extends
    library_items ||--o| television_series : extends
    television_series ||--o{ seasons : has
    seasons ||--o{ episodes : contains
    provider_connections ||--o{ jellyfin_queue_items : queues
    library_items ||--o| reading_series : extends
    games ||--o{ gaming_sessions : tracks
    games ||--o{ playtime_adjustments : adjusts
    reading_series ||--o{ books : contains
```

## Key Design Principles
- **Data Ownership Separation**: `imported_metadata` holds raw provider snapshots; `metadata_overrides` stores user-edited fields so syncs never overwrite local customizations.
- **Unique External Identifiers**: `(provider_connection_id, external_id)` is unique per connection, preventing ID collisions across multiple servers.
- **Suppression Tables**: `suppressed_library_items` and `suppressed_activity_events` ensure deleted imported items/events are not recreated on subsequent syncs.
- **Integer Seconds**: All durations are stored as integer `seconds` and timestamps in `UTC`.
