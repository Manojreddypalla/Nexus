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
- **Capabilities**: Library discovery, series/book/page synchronization, authenticated artwork and progress observation without fabricating reading duration. The fixed eight-item Read section remains compact; library filtering is inside the book views. Read-only by default.

## 4. Epic Games

- **Connect**: Open Integrations → Epic Games → Connect. Sign in and complete 2FA on Epic's own website, then paste its one-use authorization code/JSON into Nexus within ten minutes. Do not enter an Epic password into Nexus.
- **Foundation**: Pinned Legendary 0.21.1 runs in a short-lived headless worker. Access/refresh tokens are encrypted on the backend; refresh rotation is saved before optional metadata retrieval. Reauthentication must match the connected account.
- **Sync**: Six hours by default, configurable, with manual Sync Now, test, pause/resume and disconnect. Disconnect removes local tokens while retaining imported games. Failed syncs preserve existing data.
- **Library**: Canonical games can have Steam and Epic ownership. Source filtering includes those shared games. Each provider's nullable playtime remains separate; the imported baseline uses the largest known aggregate to avoid potential overlap. Manual sessions, adjustments and overrides remain authoritative.
- **Metadata**: Owned apps, descriptions, developers/artwork, supported achievements, explicit acquisition dates, owned DLC links and optional cloud-save metadata are imported when returned. Cloud metadata excludes signed download links and never downloads saves.
- **Limits**: Missing last-played dates, original release dates, genres, screenshots, profile information and other fields remain unknown. Acquisitions do not distinguish purchases from free claims. Wishlist, payment receipts/prices and local install state are not supplied by this integration. Imported lifetime playtime creates no fictional sessions.
- **Fallback**: Legendary JSON/CSV preview/import remains in System → Import / Export. An official Epic launcher, Wine, GPU or graphical environment is not required.

See [API_CONTRACT.md](API_CONTRACT.md) for exact calls, [the dated verification report](EPIC_HOMELAB_REPORT.md) for live results and [third-party notices](THIRD_PARTY_NOTICES.md) for dependency/license notices.

## 5. Homelab SSH

Add configured Linux hosts from Home Server → Servers or SSH Connections. Verify their host fingerprints before accepting them. Credentials stay encrypted on the backend; ordinary monitoring is read-only. Management and terminal are separately disabled by default and require deliberate configuration/reauthentication. Neither the browser nor Android opens SSH independently. See [the web guide](HOMELAB_WEB_GUIDE.md).
