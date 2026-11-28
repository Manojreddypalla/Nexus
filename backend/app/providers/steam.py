import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

import httpx

from app.core.security import sanitize_log_message
from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability

STEAM_API_BASE = "https://api.steampowered.com"
STEAM_OPENID_ENDPOINT = "https://steamcommunity.com/openid/login"

_STEAMID64_RE = re.compile(r"^\d{17}$")
_PROFILES_URL_RE = re.compile(r"^https?://(?:www\.)?steamcommunity\.com/profiles/(\d{17})/?$", re.IGNORECASE)
_VANITY_URL_RE = re.compile(r"^https?://(?:www\.)?steamcommunity\.com/id/([a-zA-Z0-9_-]+)/?$", re.IGNORECASE)


def parse_steam_identifier(raw: str) -> Tuple[str, str]:
    """Parse a SteamID64, /profiles/<id> URL, or /id/<vanity> URL.

    Rejects plain arbitrary strings (such as browser-autofilled usernames) to prevent
    sending invalid identifiers to Steam's numeric-only endpoints.
    """
    cleaned = (raw or "").strip()
    if not cleaned:
        raise ValueError("SteamID64 or Steam profile URL is required.")
    if _STEAMID64_RE.match(cleaned):
        return ("steamid64", cleaned)

    # Strip query string / fragment from URLs if present
    if cleaned.lower().startswith(("http://", "https://")):
        parsed = urlparse(cleaned)
        cleaned_no_qs = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        m_prof = _PROFILES_URL_RE.match(cleaned_no_qs)
        if m_prof:
            return ("steamid64", m_prof.group(1))
        m_vanity = _VANITY_URL_RE.match(cleaned_no_qs)
        if m_vanity:
            return ("vanity", m_vanity.group(1))

    raise ValueError(
        "Invalid Steam identifier. Enter a 17-digit SteamID64 (e.g. 76561198012345678) "
        "or a Steam Community profile URL (https://steamcommunity.com/profiles/... or https://steamcommunity.com/id/...)."
    )


class SteamProvider(BaseProvider):
    provider_type = "steam"
    capabilities = {
        ProviderCapability.AUTHENTICATE,
        ProviderCapability.TEST_CONNECTION,
        ProviderCapability.FETCH_LIBRARY,
        ProviderCapability.FETCH_METADATA,
        ProviderCapability.FETCH_ARTWORK,
        ProviderCapability.FETCH_PROGRESS,
        ProviderCapability.SYNCHRONIZE,
        ProviderCapability.DISCONNECT,
    }

    @staticmethod
    def build_openid_login_url(return_to: str, realm: str) -> str:
        params = {
            "openid.ns": "http://specs.openid.net/auth/2.0",
            "openid.mode": "checkid_setup",
            "openid.return_to": return_to,
            "openid.realm": realm,
            "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
            "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
        }
        return f"{STEAM_OPENID_ENDPOINT}?{urlencode(params)}"

    @staticmethod
    def extract_steamid_from_claimed_id(claimed_id: str) -> Optional[str]:
        for prefix in ("https://steamcommunity.com/openid/id/", "http://steamcommunity.com/openid/id/"):
            if claimed_id.startswith(prefix):
                sid = claimed_id[len(prefix):].strip("/")
                if _STEAMID64_RE.match(sid):
                    return sid
        return None

    @staticmethod
    async def verify_openid_assertion(params: Dict[str, str], client: Optional[httpx.AsyncClient] = None) -> Optional[str]:
        """Verify Steam OpenID 2.0 assertion server-side with Steam before trusting claimed_id."""
        claimed_id = params.get("openid.claimed_id", "")
        sid = SteamProvider.extract_steamid_from_claimed_id(claimed_id)
        if not sid:
            return None

        verify_payload = {k: v for k, v in params.items() if k.startswith("openid.")}
        verify_payload["openid.mode"] = "check_authentication"

        own_client = client is None
        http = client or httpx.AsyncClient(timeout=15.0)
        try:
            resp = await http.post(STEAM_OPENID_ENDPOINT, data=verify_payload)
            if resp.status_code != 200:
                return None
            if "is_valid:true" in resp.text:
                return sid
            return None
        except httpx.HTTPError:
            return None
        finally:
            if own_client:
                await http.aclose()

    def _get_creds(self) -> Tuple[str, str]:
        api_key = str(self.credentials.get("api_key", "") or "").strip()
        raw_id = str(self.credentials.get("steam_id", "") or self.config.get("steam_id", "") or "").strip()
        return api_key, raw_id

    async def _resolve_steam_id(self, api_key: str, raw_identifier: str, client: httpx.AsyncClient) -> str:
        kind, val = parse_steam_identifier(raw_identifier)
        if kind == "steamid64":
            return val
        resp = await client.get(
            f"{STEAM_API_BASE}/ISteamUser/ResolveVanityURL/v1/",
            params={"key": api_key, "vanityurl": val},
        )
        self._raise_for_steam_status(resp, api_key, "ResolveVanityURL")
        data = resp.json().get("response", {})
        if data.get("success") != 1 or not _STEAMID64_RE.match(str(data.get("steamid", ""))):
            raise ValueError(f"Could not resolve Steam vanity URL '{val}' to a SteamID64.")
        return str(data["steamid"])

    @staticmethod
    def _raise_for_steam_status(resp: httpx.Response, api_key: str, endpoint_name: str) -> None:
        code = resp.status_code
        if code == 200:
            return
        snippet = sanitize_log_message((resp.text or "")[:200], [api_key])
        if code == 400:
            raise ValueError(
                f"Steam API rejected the request to {endpoint_name} (HTTP 400 Bad Request). "
                f"Verify your SteamID64 and parameters. Details: {snippet}"
            )
        if code in (401, 403):
            raise PermissionError(
                f"Steam Web API key was rejected on {endpoint_name} (HTTP {code}). "
                "Verify your API key at https://steamcommunity.com/dev/apikey."
            )
        if code == 429:
            raise RuntimeError("Steam API rate limit reached (HTTP 429). Please wait and try again.")
        if code >= 500:
            raise RuntimeError(f"Steam API is temporarily unavailable (HTTP {code}).")
        raise RuntimeError(f"Unexpected Steam API response (HTTP {code}) on {endpoint_name}: {snippet}")

    async def test_connection(self) -> ConnectionTestResult:
        api_key, raw_id = self._get_creds()
        if not api_key:
            return ConnectionTestResult(ok=False, message="Steam Web API key is required.")
        if not raw_id:
            return ConnectionTestResult(ok=False, message="SteamID64 or Steam profile URL is required.")

        start = time.monotonic()
        client = self._make_client()
        close_after = self._external_client is None
        try:
            steam_id = await self._resolve_steam_id(api_key, raw_id, client)

            # Step 1: Verify account identity via GetPlayerSummaries/v2/
            sum_resp = await client.get(
                f"{STEAM_API_BASE}/ISteamUser/GetPlayerSummaries/v2/",
                params={"key": api_key, "steamids": steam_id},
            )
            self._raise_for_steam_status(sum_resp, api_key, "GetPlayerSummaries")
            sum_json = sum_resp.json()
            players = sum_json.get("response", {}).get("players")
            if not isinstance(players, list) or not players:
                return ConnectionTestResult(
                    ok=False,
                    message=f"No Steam account found for SteamID64 {steam_id}.",
                    response_time_ms=int((time.monotonic() - start) * 1000),
                )
            player = players[0]
            vis = player.get("communityvisibilitystate", 1)
            persona_name = player.get("personaname", steam_id)

            # Step 2: Verify library access via GetOwnedGames/v1/
            owned_resp = await client.get(
                f"{STEAM_API_BASE}/IPlayerService/GetOwnedGames/v1/",
                params={
                    "key": api_key,
                    "steamid": steam_id,
                    "include_appinfo": "true",
                    "include_played_free_games": "true",
                    "format": "json",
                },
            )
            elapsed = int((time.monotonic() - start) * 1000)
            self._raise_for_steam_status(owned_resp, api_key, "GetOwnedGames")
            owned_json = owned_resp.json()
            body = owned_json.get("response")
            if not isinstance(body, dict):
                return ConnectionTestResult(
                    ok=False,
                    message="Unexpected response format from Steam GetOwnedGames.",
                    response_time_ms=elapsed,
                )

            # Distinguish genuinely empty library (game_count == 0) vs private/inaccessible ({})
            if "games" in body:
                game_count = len(body["games"])
                lib_accessible = True
            elif body.get("game_count") == 0:
                game_count = 0
                lib_accessible = True
            else:
                game_count = 0
                lib_accessible = False

            details = {
                "steam_id": str(steam_id),
                "persona_name": persona_name,
                "avatar": player.get("avatarfull"),
                "profile_url": player.get("profileurl"),
                "visibility": vis,
                "account_verified": True,
                "library_accessible": lib_accessible,
                "game_count": game_count,
                "sanitized_debug": f"GetPlayerSummaries: 200 OK; GetOwnedGames: 200 OK (accessible={lib_accessible}, games={game_count})",
            }

            if not lib_accessible:
                return ConnectionTestResult(
                    ok=False,
                    message=(
                        f"Verified Steam account '{persona_name}' ({steam_id}), but game library is private or inaccessible. "
                        "Set Steam Profile → Privacy Settings → Game details to Public."
                    ),
                    response_time_ms=elapsed,
                    details=details,
                )

            return ConnectionTestResult(
                ok=True,
                message=f"Verified '{persona_name}' ({steam_id}) — {game_count} games accessible.",
                response_time_ms=elapsed,
                details=details,
            )
        except (ValueError, PermissionError, RuntimeError) as exc:
            return ConnectionTestResult(ok=False, message=str(exc))
        except httpx.TimeoutException:
            return ConnectionTestResult(ok=False, message="Steam API request timed out. Please try again.")
        except httpx.HTTPError as exc:
            return ConnectionTestResult(ok=False, message=sanitize_log_message(f"Steam network error: {exc}", [api_key]))
        except Exception as exc:
            return ConnectionTestResult(ok=False, message=sanitize_log_message(f"Unexpected Steam error: {exc}", [api_key]))
        finally:
            if close_after:
                await client.aclose()

    async def fetch_library(self) -> List[Dict[str, Any]]:
        api_key, raw_id = self._get_creds()
        if not api_key or not raw_id:
            raise ValueError("Missing Steam API key or SteamID64")

        client = self._make_client()
        close_after = self._external_client is None
        try:
            steam_id = await self._resolve_steam_id(api_key, raw_id, client)
            owned_resp = await client.get(
                f"{STEAM_API_BASE}/IPlayerService/GetOwnedGames/v1/",
                params={
                    "key": api_key,
                    "steamid": steam_id,
                    "include_appinfo": "true",
                    "include_played_free_games": "true",
                    "format": "json",
                },
            )
            self._raise_for_steam_status(owned_resp, api_key, "GetOwnedGames")
            body = owned_resp.json().get("response")
            if not isinstance(body, dict):
                raise RuntimeError("Unexpected response format from Steam GetOwnedGames.")
            if "games" not in body:
                if body.get("game_count") == 0:
                    return []
                raise PermissionError(
                    "Steam returned no game list. Ensure your Steam Game Details privacy setting is set to Public."
                )

            games = body.get("games", [])
            recent_map: Dict[int, int] = {}
            try:
                rec_resp = await client.get(
                    f"{STEAM_API_BASE}/IPlayerService/GetRecentlyPlayedGames/v1/",
                    params={"key": api_key, "steamid": steam_id, "format": "json"},
                )
                if rec_resp.status_code == 200:
                    for rg in rec_resp.json().get("response", {}).get("games", []):
                        recent_map[int(rg["appid"])] = int(rg.get("playtime_2weeks", 0)) * 60
            except httpx.HTTPError:
                pass

            normalized: List[Dict[str, Any]] = []
            for g in games:
                appid = int(g["appid"])
                playtime_seconds = int(g.get("playtime_forever", 0)) * 60
                recent_seconds = recent_map.get(appid, int(g.get("playtime_2weeks", 0)) * 60)
                icon_hash = g.get("img_icon_url")
                icon_url = (
                    f"https://media.steampowered.com/steamcommunity/public/images/apps/{appid}/{icon_hash}.jpg"
                    if icon_hash
                    else None
                )
                normalized.append(
                    {
                        "external_id": str(appid),
                        "steam_appid": appid,
                        "media_type": "game",
                        "title": g.get("name", f"Steam App {appid}"),
                        "source": "steam",
                        "steam_playtime_seconds": playtime_seconds,
                        "steam_recent_2w_seconds": recent_seconds,
                        "last_played_ts": g.get("rtime_last_played"),
                        "cover_url": f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
                        "banner_url": f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/library_hero.jpg",
                        "logo_url": f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/logo.png",
                        "icon_url": icon_url,
                        "external_url": f"https://store.steampowered.com/app/{appid}",
                        "raw": g,
                    }
                )
            return normalized
        finally:
            if close_after:
                await client.aclose()

    async def fetch_achievements(self, appid: int) -> List[Dict[str, Any]]:
        api_key, raw_id = self._get_creds()
        if not api_key or not raw_id:
            return []
        client = self._make_client()
        close_after = self._external_client is None
        try:
            steam_id = await self._resolve_steam_id(api_key, raw_id, client)
            resp = await client.get(
                f"{STEAM_API_BASE}/ISteamUserStats/GetPlayerAchievements/v1/",
                params={"appid": appid, "key": api_key, "steamid": steam_id},
            )
            if resp.status_code != 200:
                return []
            stats = resp.json().get("playerstats", {})
            if not stats.get("success"):
                return []
            return [
                {
                    "external_id": a.get("apiname", ""),
                    "name": a.get("name") or a.get("apiname", ""),
                    "description": a.get("description"),
                    "is_unlocked": bool(a.get("achieved", 0)),
                    "unlocktime": a.get("unlocktime"),
                }
                for a in stats.get("achievements", [])
            ]
        except Exception:
            return []
        finally:
            if close_after:
                await client.aclose()
