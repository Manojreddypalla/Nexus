# INTEGRATIONS.md — Provider Setup & Capabilities

## 1. Steam
- **Setup**: Obtain a Steam Web API key at `https://steamcommunity.com/dev/apikey`, enter your 17-digit `SteamID64`, `/profiles/<id>` URL, or `/id/<vanity>` URL (or click **Link Steam** for server-side verified OpenID), and ensure your Steam Game Details privacy is **Public**.
- **Endpoints Used**: `ISteamUser/ResolveVanityURL/v1`, `ISteamUser/GetPlayerSummaries/v2`, `IPlayerService/GetOwnedGames/v1`, `IPlayerService/GetRecentlyPlayedGames/v1`, `ISteamUserStats/GetPlayerAchievements/v1`.
- **Limitations**: Steam API polling cannot detect exact process start/stop times. Nexus records observed playtime increases without fabricating session timestamps.

## 2. Jellyfin
- **Setup**: Enter your Jellyfin server URL (LAN IP or remote HTTPS) and either an API key or your Jellyfin username/password (exchanged for an authorized token via `/Users/AuthenticateByName`; plaintext password is never stored).
- **Capabilities**: Dynamic video library discovery (`/Users/{id}/Views`, excluding non-video libraries like Books/Music from Watch), Movies/Series/Seasons/Episodes sync, technical `MediaSources`/`MediaStreams` extraction, Continue Watching (`/Items/Resume`), Next Up (`/Shows/NextUp`), active session monitoring (`/Sessions`), proxied artwork (`/api/v1/artwork/jellyfin/...`), granular **Diagnose** checks, and optional `/api/v1/webhooks/jellyfin` receiver. Read-only by default.

## 3. Komga
- **Setup**: In Komga → **Account Settings → API Keys**, generate a key named `Nexus`, then enter your Komga URL and API key (`X-API-Key`).
- **Capabilities**: Dynamic library discovery (`/api/v1/libraries`) populating the **Read** sidebar, series/book/page sync (`/api/v1/series/list`), and reading progress observation without fabricating reading duration. Read-only by default.

## 4. Epic Games (Experimental / Import-Only)
- **Setup**: Epic Games does not offer an official consumer library API. Export your library with Legendary:
  ```bash
  legendary list-games --json > epic.json
  ```
  Then upload or paste `epic.json` in **System → Import / Export → Epic Games Import** for duplicate detection, preview, and import.
