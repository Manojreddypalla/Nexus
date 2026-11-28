import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx

from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability

STEAM_API_BASE = "https://api.steampowered.com"
STEAM_OPENID_ENDPOINT = "https://steamcommunity.com/openid/login"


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
        prefix = "https://steamcommunity.com/openid/id/"
        if claimed_id.startswith(prefix):
            sid = claimed_id[len(prefix):].strip("/")
            if sid.isdigit():
                return sid
        return None

    def _get_creds(self):
        api_key = self.credentials.get("api_key", "")
        steam_id = self.credentials.get("steam_id", "") or self.config.get("steam_id", "")
        return api_key, steam_id

    async def test_connection(self) -> ConnectionTestResult:
        api_key, steam_id = self._get_creds()
        if not api_key or not steam_id:
            return ConnectionTestResult(ok=False, message="Steam API key and SteamID64 are required")

        start = time.monotonic()
        client = self._make_client()
        close_after = self._external_client is None
        try:
            resp = await client.get(
                f"{STEAM_API_BASE}/ISteamUser/GetPlayerSummaries/v0002/",
                params={"key": api_key, "steamids": steam_id},
            )
            elapsed = int((time.monotonic() - start) * 1000)
            if resp.status_code == 403:
                return ConnectionTestResult(ok=False, message="Invalid Steam Web API key (403 Forbidden)", response_time_ms=elapsed)
            resp.raise_for_status()
            players = resp.json().get("response", {}).get("players", [])
            if not players:
                return ConnectionTestResult(ok=False, message="SteamID64 not found", response_time_ms=elapsed)
            player = players[0]
            vis = player.get("communityvisibilitystate", 1)
            msg = f"Connected as {player.get('personaname', steam_id)}"
            if vis != 3:
                msg += " (Warning: Profile appears private; game library may be inaccessible)"
            return ConnectionTestResult(
                ok=True,
                message=msg,
                response_time_ms=elapsed,
                details={"persona_name": player.get("personaname"), "visibility": vis, "avatar": player.get("avatarfull")},
            )
        except httpx.HTTPError as exc:
            return ConnectionTestResult(ok=False, message=f"Steam API error: {exc}")
        finally:
            if close_after:
                await client.aclose()

    async def fetch_library(self) -> List[Dict[str, Any]]:
        api_key, steam_id = self._get_creds()
        if not api_key or not steam_id:
            raise ValueError("Missing Steam API key or SteamID64")

        client = self._make_client()
        close_after = self._external_client is None
        try:
            owned_resp = await client.get(
                f"{STEAM_API_BASE}/IPlayerService/GetOwnedGames/v0001/",
                params={
                    "key": api_key,
                    "steamid": steam_id,
                    "include_appinfo": 1,
                    "include_played_free_games": 1,
                    "format": "json",
                },
            )
            if owned_resp.status_code == 403:
                raise PermissionError("Steam Web API key rejected (403)")
            owned_resp.raise_for_status()
            body = owned_resp.json().get("response", {})
            if not body or "games" not in body:
                raise PermissionError(
                    "Steam returned no game list. Ensure your Steam Game Details privacy setting is set to Public."
                )

            games = body.get("games", [])
            recent_map: Dict[int, int] = {}
            try:
                rec_resp = await client.get(
                    f"{STEAM_API_BASE}/IPlayerService/GetRecentlyPlayedGames/v0001/",
                    params={"key": api_key, "steamid": steam_id, "format": "json"},
                )
                if rec_resp.status_code == 200:
                    for rg in rec_resp.json().get("response", {}).get("games", []):
                        recent_map[rg["appid"]] = int(rg.get("playtime_2weeks", 0)) * 60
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
        api_key, steam_id = self._get_creds()
        if not api_key or not steam_id:
            return []
        client = self._make_client()
        close_after = self._external_client is None
        try:
            resp = await client.get(
                f"{STEAM_API_BASE}/ISteamUserStats/GetPlayerAchievements/v0001/",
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
        except httpx.HTTPError:
            return []
        finally:
            if close_after:
                await client.aclose()
