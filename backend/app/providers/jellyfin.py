import time
from typing import Any, Dict, List, Optional

import httpx

from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability


class JellyfinProvider(BaseProvider):
    """Read-only Jellyfin provider for Movies, TV Shows, Anime, Seasons, Episodes, and Watch Progress."""

    provider_type = "jellyfin"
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

    def _headers(self) -> Dict[str, str]:
        token = self.credentials.get("api_key") or self.credentials.get("access_token") or ""
        auth_val = 'MediaBrowser Client="Nexus", Device="NexusServer", DeviceId="nexus-01", Version="1.0.0"'
        if token:
            auth_val += f', Token="{token}"'
        headers = {"Authorization": auth_val, "Accept": "application/json"}
        if token:
            headers["X-Emby-Token"] = token
        return headers

    async def test_connection(self) -> ConnectionTestResult:
        if not self.base_url:
            return ConnectionTestResult(ok=False, message="Jellyfin server URL is required")
        start = time.monotonic()
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            resp = await client.get(f"{self.base_url}/System/Info")
            elapsed = int((time.monotonic() - start) * 1000)
            if resp.status_code == 401:
                return ConnectionTestResult(ok=False, message="Jellyfin authentication failed (401)", response_time_ms=elapsed)
            resp.raise_for_status()
            info = resp.json()
            users = []
            libs = []
            try:
                u_resp = await client.get(f"{self.base_url}/Users")
                if u_resp.status_code == 200:
                    users = [{"id": u["Id"], "name": u.get("Name", u["Id"])} for u in u_resp.json()]
                    uid = self.credentials.get("jellyfin_user_id") or self.config.get("jellyfin_user_id") or (users[0]["id"] if users else None)
                    if uid:
                        v_resp = await client.get(f"{self.base_url}/Users/{uid}/Views")
                        if v_resp.status_code == 200:
                            libs = [{"id": v["Id"], "name": v.get("Name", v["Id"])} for v in v_resp.json().get("Items", [])]
            except httpx.HTTPError:
                pass
            return ConnectionTestResult(
                ok=True,
                message=f"Connected to {info.get('ServerName', 'Jellyfin')}",
                response_time_ms=elapsed,
                version=info.get("Version"),
                details={"server_name": info.get("ServerName"), "id": info.get("Id"), "users": users, "libraries": libs},
            )
        except httpx.HTTPError as exc:
            return ConnectionTestResult(ok=False, message=f"Jellyfin connection error: {exc}")
        finally:
            if close_after:
                await client.aclose()

    async def _resolve_user_id(self, client: httpx.AsyncClient) -> str:
        uid = self.credentials.get("jellyfin_user_id") or self.config.get("jellyfin_user_id")
        if uid:
            return uid
        resp = await client.get(f"{self.base_url}/Users", headers=self._headers())
        resp.raise_for_status()
        users = resp.json()
        if not users:
            raise ValueError("No Jellyfin users returned by server")
        return users[0]["Id"]

    async def fetch_library(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            raise ValueError("Jellyfin server URL is required")

        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            jf_user_id = await self._resolve_user_id(client)
            selected_libs = set(self.config.get("libraries") or [])

            # Fetch views/libraries to detect Anime vs TV Shows
            views_resp = await client.get(f"{self.base_url}/Users/{jf_user_id}/Views", headers=self._headers())
            lib_map: Dict[str, str] = {}
            if views_resp.status_code == 200:
                for v in views_resp.json().get("Items", []):
                    lib_map[v["Id"]] = v.get("Name", "")

            results: List[Dict[str, Any]] = []
            start_index = 0
            limit = 200
            while True:
                resp = await client.get(
                    f"{self.base_url}/Users/{jf_user_id}/Items",
                    headers=self._headers(),
                    params={
                        "Recursive": "true",
                        "IncludeItemTypes": "Movie,Series",
                        "Fields": "Overview,Genres,People,RunTimeTicks,PremiereDate,ProductionYear,ParentId",
                        "StartIndex": start_index,
                        "Limit": limit,
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
                items = payload.get("Items", [])
                if not items:
                    break

                for it in items:
                    item_id = it["Id"]
                    parent_id = it.get("ParentId", "")
                    lib_name = lib_map.get(parent_id, "")
                    if selected_libs and lib_name and lib_name not in selected_libs and parent_id not in selected_libs:
                        continue

                    jf_type = it.get("Type", "Movie")
                    is_anime = "anime" in lib_name.lower() or any("anime" in g.lower() for g in it.get("Genres", []))
                    media_type = "movie" if jf_type == "Movie" else ("anime" if is_anime else "tv_show")
                    runtime_ticks = it.get("RunTimeTicks") or 0
                    runtime_seconds = int(runtime_ticks / 10_000_000) if runtime_ticks else None

                    user_data = it.get("UserData") or {}
                    playback_pos_ticks = user_data.get("PlaybackPositionTicks") or 0
                    pos_seconds = int(playback_pos_ticks / 10_000_000)
                    played = bool(user_data.get("Played", False))
                    play_count = int(user_data.get("PlayCount", 0))
                    pct = 100.0 if played else (
                        round(min(99.0, (pos_seconds / runtime_seconds) * 100.0), 1)
                        if runtime_seconds and pos_seconds > 0
                        else 0.0
                    )

                    directors = [p["Name"] for p in it.get("People", []) if p.get("Type") == "Director" and p.get("Name")]
                    cast = [p["Name"] for p in it.get("People", []) if p.get("Type") == "Actor" and p.get("Name")][:10]

                    results.append(
                        {
                            "external_id": item_id,
                            "media_type": media_type,
                            "title": it.get("Name", "Untitled"),
                            "description": it.get("Overview"),
                            "release_date": (it.get("PremiereDate") or "")[:10] or None,
                            "genres": it.get("Genres", []),
                            "runtime_seconds": runtime_seconds,
                            "director": directors[0] if directors else None,
                            "cast_list": cast,
                            "library_name": lib_name,
                            "is_anime": is_anime,
                            "played": played,
                            "play_count": play_count,
                            "position_seconds": pos_seconds,
                            "completion_percent": pct,
                            "last_played_date": user_data.get("LastPlayedDate"),
                            "is_favorite": bool(user_data.get("IsFavorite", False)),
                            "cover_url": f"{self.base_url}/Items/{item_id}/Images/Primary",
                            "banner_url": f"{self.base_url}/Items/{item_id}/Images/Backdrop",
                            "external_url": f"{self.base_url}/web/index.html#!/details?id={item_id}",
                            "raw": it,
                        }
                    )

                start_index += len(items)
                if start_index >= payload.get("TotalRecordCount", 0):
                    break

            return results
        finally:
            if close_after:
                await client.aclose()
