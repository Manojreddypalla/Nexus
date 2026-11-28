# Nexus Analytics Architecture (`v0.3`)

## Centralized Backend Analytics Engine

All dashboard and analytics calculations live in a single shared backend module:
- `backend/app/analytics/service.py`
- Exposed via `backend/app/api/analytics.py`:
  - `GET /api/v1/analytics/dashboard?activity_days=30`
  - `GET /api/v1/analytics/overview?year=2026&media_category=gaming`

Both the **Web Frontend** and the **Android Capacitor App** consume these exact endpoints, guaranteeing identical numbers across all devices.

## Data Provenance & Honesty Rules

1. **Steam Imported Playtime**:
   - Steam's `GetOwnedGames` provides lifetime aggregate playtime (`steam_playtime_seconds`) and a rolling 2-week total (`steam_recent_2w_seconds`), without per-day historical timestamps.
   - Nexus **never fabricates historical timestamps** for imported Steam hours.
   - Only **observed Steam playtime deltas** between syncs (`steam_playtime_observed`), **manual dated sessions**, and **Nexus timer sessions** appear in the dated activity chart and calendar heatmap.
2. **Historical Engagement vs. Personal Play Status**:
   - Steam games with imported playtime > 0 are classified with `historical_engagement = "previously_played"` and default `status = "unspecified"` (unless the user explicitly sets `playing`, `completed`, `on_hold`, `dropped`, etc.).
   - `Currently Playing` reflects only games explicitly marked `playing` or `replaying`.
3. **Sub-Minute Session Formatting**:
   - Recorded sessions under 60 seconds display exact seconds (e.g. `2s`) instead of rounding down to `0m`.
4. **Watch & Reading Time**:
   - Unavailable or untracked metrics return `null` and render as `"Not tracked"` / `"Unavailable"` rather than misleading `0h` totals.
