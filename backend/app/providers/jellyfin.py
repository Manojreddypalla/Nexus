import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.security import sanitize_log_message
from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability

NON_VIDEO_CATEGORIES = {"books", "music", "playlists", "photos"}


def _ticks_to_seconds(ticks: Optional[int]) -> int:
    if not ticks or ticks <= 0:
        return 0
    return int(ticks / 10_000_000)


def _calc_progress_percent(pos_sec: int, runtime_sec: Optional[int], played: bool = False) -> float:
    if played:
        return 100.0
    if not runtime_sec or runtime_sec <= 0 or pos_sec <= 0:
        return 0.0
    pct = (pos_sec / runtime_sec) * 100.0
    return round(max(0.0, min(99.9, pct)), 1)


def _extract_media_info(item: Dict[str, Any]) -> Dict[str, Any]:
    sources = item.get("MediaSources") or []
    if not sources:
        return {}
    src = sources[0]
    streams = src.get("MediaStreams") or []
    video = next((s for s in streams if s.get("Type") == "Video"), None)
    audios = [s for s in streams if s.get("Type") == "Audio"]
    subs = [s for s in streams if s.get("Type") == "Subtitle"]

    info: Dict[str, Any] = {
        "container": src.get("Container"),
        "bitrate": src.get("Bitrate"),
        "size_bytes": src.get("Size"),
        "media_sources_count": len(sources),
    }
    if video:
        w, h = video.get("Width"), video.get("Height")
        res = f"{w}x{h}" if w and h else None
        if h:
            if h >= 2100:
                res = f"4K ({w}x{h})"
            elif h >= 1000:
                res = f"1080p ({w}x{h})"
            elif h >= 700:
                res = f"720p ({w}x{h})"
        info.update(
            {
                "video_codec": video.get("Codec"),
                "resolution": res,
                "fps": video.get("AverageFrameRate") or video.get("RealFrameRate"),
                "hdr": video.get("VideoRange") if video.get("VideoRange") not in (None, "SDR") else None,
                "dolby_vision": "Dolby Vision" if "dv" in str(video.get("VideoRangeType", "")).lower() or video.get("DvProfile") else None,
            }
        )
    if audios:
        a0 = audios[0]
        info.update(
            {
                "audio_codec": a0.get("Codec"),
                "audio_channels": a0.get("Channels"),
                "audio_languages": sorted({a.get("Language") for a in audios if a.get("Language")}),
            }
        )
    if subs:
        info["subtitle_languages"] = sorted({s.get("Language") for s in subs if s.get("Language")})
    return {k: v for k, v in info.items() if v is not None}


class JellyfinProvider(BaseProvider):
    """Read-only Jellyfin provider with dynamic library discovery, Resume, Next Up, Seasons/Episodes, Technical Info, and Active Sessions."""

    provider_type = "jellyfin"
    capabilities = {
        ProviderCapability.AUTHENTICATE,
        ProviderCapability.TEST_CONNECTION,
        ProviderCapability.FETCH_LIBRARY,
        ProviderCapability.FETCH_METADATA,
        ProviderCapability.FETCH_ARTWORK,
        ProviderCapability.FETCH_PROGRESS,
        ProviderCapability.FETCH_ACTIVITY,
        ProviderCapability.SYNCHRONIZE,
        ProviderCapability.DISCONNECT,
    }

    def _headers(self) -> Dict[str, str]:
        token = self.credentials.get("api_key") or self.credentials.get("access_token") or ""
        auth_val = 'MediaBrowser Client="Nexus", Device="NexusServer", DeviceId="nexus-01", Version="0.2.0"'
        if token:
            auth_val += f', Token="{token}"'
        headers = {"Authorization": auth_val, "Accept": "application/json"}
        if token:
            headers["X-Emby-Token"] = token
        return headers

    def _secret_list(self) -> List[str]:
        return [str(v) for v in self.credentials.values() if isinstance(v, str) and v]

    @staticmethod
    async def authenticate_with_password(base_url: str, username: str, password: str) -> Dict[str, str]:
        url = base_url.rstrip("/")
        auth_header = 'MediaBrowser Client="Nexus", Device="NexusServer", DeviceId="nexus-01", Version="0.2.0"'
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            resp = await client.post(
                f"{url}/Users/AuthenticateByName",
                headers={"Authorization": auth_header, "Content-Type": "application/json"},
                json={"Username": username, "Pw": password},
            )
            if resp.status_code == 401:
                raise PermissionError("Invalid Jellyfin username or password")
            resp.raise_for_status()
            data = resp.json()
            return {
                "access_token": data["AccessToken"],
                "jellyfin_user_id": data["User"]["Id"],
                "jellyfin_username": data["User"].get("Name", username),
            }

    async def _resolve_user_id(self, client: httpx.AsyncClient) -> str:
        uid = self.credentials.get("jellyfin_user_id") or self.config.get("jellyfin_user_id")
        if uid:
            return uid
        # Try /Users/Me first (works for user access tokens)
        me_resp = await client.get(f"{self.base_url}/Users/Me", headers=self._headers())
        if me_resp.status_code == 200:
            me = me_resp.json()
            if me.get("Id"):
                return me["Id"]
        resp = await client.get(f"{self.base_url}/Users", headers=self._headers())
        resp.raise_for_status()
        users = resp.json()
        if not users:
            raise ValueError("No Jellyfin users returned by server")
        return users[0]["Id"]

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
            uid = None
            try:
                u_resp = await client.get(f"{self.base_url}/Users")
                if u_resp.status_code == 200:
                    users = [{"id": u["Id"], "name": u.get("Name", u["Id"])} for u in u_resp.json()]
                uid = await self._resolve_user_id(client)
                v_resp = await client.get(f"{self.base_url}/Users/{uid}/Views")
                if v_resp.status_code == 200:
                    libs = [
                        {
                            "id": v["Id"],
                            "name": v.get("Name", v["Id"]),
                            "collection_type": v.get("CollectionType", "unknown"),
                        }
                        for v in v_resp.json().get("Items", [])
                    ]
            except httpx.HTTPError:
                pass
            return ConnectionTestResult(
                ok=True,
                message=f"Connected to {info.get('ServerName', 'Jellyfin')} (v{info.get('Version', '?')})",
                response_time_ms=elapsed,
                version=info.get("Version"),
                details={
                    "server_name": info.get("ServerName"),
                    "id": info.get("Id"),
                    "jellyfin_user_id": uid,
                    "users": users,
                    "libraries": libs,
                },
            )
        except httpx.HTTPError as exc:
            return ConnectionTestResult(ok=False, message=sanitize_log_message(f"Jellyfin connection error: {exc}", self._secret_list()))
        finally:
            if close_after:
                await client.aclose()

    async def diagnose(self) -> Dict[str, Any]:
        """Run granular capability diagnostics for Authentication, User, Libraries, UserData, Resume, NextUp, and Sessions."""
        diag: Dict[str, Any] = {
            "server": {"ok": False},
            "user": {"ok": False},
            "libraries": {"ok": False, "count": 0},
            "resume": {"ok": False, "count": 0},
            "next_up": {"ok": False, "count": 0},
            "sessions": {"ok": False, "count": 0},
        }
        if not self.base_url:
            return diag
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            r_sys = await client.get(f"{self.base_url}/System/Info", headers=self._headers())
            if r_sys.status_code == 200:
                s = r_sys.json()
                diag["server"] = {"ok": True, "name": s.get("ServerName"), "version": s.get("Version")}
            else:
                diag["server"] = {"ok": False, "status": r_sys.status_code}
                return diag

            uid = await self._resolve_user_id(client)
            r_usr = await client.get(f"{self.base_url}/Users/{uid}", headers=self._headers())
            if r_usr.status_code == 200:
                u = r_usr.json()
                diag["user"] = {"ok": True, "id": u.get("Id"), "name": u.get("Name")}

            r_views = await client.get(f"{self.base_url}/Users/{uid}/Views", headers=self._headers())
            if r_views.status_code == 200:
                items = r_views.json().get("Items", [])
                diag["libraries"] = {"ok": True, "count": len(items)}

            r_res = await client.get(f"{self.base_url}/Users/{uid}/Items/Resume", headers=self._headers(), params={"MediaTypes": "Video", "Limit": 25})
            if r_res.status_code == 200:
                diag["resume"] = {"ok": True, "count": len(r_res.json().get("Items", []))}
            else:
                diag["resume"] = {"ok": False, "status": r_res.status_code}

            r_nu = await client.get(f"{self.base_url}/Shows/NextUp", headers=self._headers(), params={"UserId": uid, "Limit": 25})
            if r_nu.status_code == 200:
                diag["next_up"] = {"ok": True, "count": len(r_nu.json().get("Items", []))}
            else:
                diag["next_up"] = {"ok": False, "status": r_nu.status_code}

            r_sess = await client.get(f"{self.base_url}/Sessions", headers=self._headers())
            if r_sess.status_code == 200:
                active = [s for s in r_sess.json() if s.get("NowPlayingItem") and s.get("UserId") == uid]
                diag["sessions"] = {"ok": True, "count": len(active)}
            else:
                diag["sessions"] = {"ok": False, "status": r_sess.status_code}
            return diag
        except Exception as exc:
            diag["error"] = sanitize_log_message(str(exc), self._secret_list())
            return diag
        finally:
            if close_after:
                await client.aclose()

    async def fetch_libraries(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            return []
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            jf_user_id = await self._resolve_user_id(client)
            views_resp = await client.get(f"{self.base_url}/Users/{jf_user_id}/Views", headers=self._headers())
            views_resp.raise_for_status()
            return [
                {
                    "external_library_id": v["Id"],
                    "name": v.get("Name", "Library"),
                    "media_category": v.get("CollectionType", "unknown"),
                }
                for v in views_resp.json().get("Items", [])
            ]
        finally:
            if close_after:
                await client.aclose()

    async def fetch_resume_items(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            return []
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            uid = await self._resolve_user_id(client)
            params = {
                "MediaTypes": "Video",
                "Fields": "Overview,Genres,RunTimeTicks,ParentId,SeriesId,SeasonId,IndexNumber,ParentIndexNumber,MediaSources",
                "Limit": 50,
            }
            resp = await client.get(f"{self.base_url}/Users/{uid}/Items/Resume", headers=self._headers(), params=params)
            if resp.status_code in (404, 405):
                resp = await client.get(f"{self.base_url}/Items/Resume", headers=self._headers(), params={"userId": uid, **params})
            resp.raise_for_status()
            out = []
            for idx, it in enumerate(resp.json().get("Items", [])):
                ud = it.get("UserData") or {}
                pos_sec = _ticks_to_seconds(ud.get("PlaybackPositionTicks"))
                run_sec = _ticks_to_seconds(it.get("RunTimeTicks")) or None
                out.append(
                    {
                        "jellyfin_item_id": it["Id"],
                        "series_jellyfin_id": it.get("SeriesId"),
                        "title": it.get("Name", "Untitled"),
                        "series_title": it.get("SeriesName"),
                        "media_type": it.get("Type", "Episode"),
                        "season_number": it.get("ParentIndexNumber"),
                        "episode_number": it.get("IndexNumber"),
                        "overview": it.get("Overview"),
                        "position_seconds": pos_sec,
                        "runtime_seconds": run_sec,
                        "completion_percent": _calc_progress_percent(pos_sec, run_sec, bool(ud.get("Played"))),
                        "last_played_date": ud.get("LastPlayedDate"),
                        "external_url": f"{self.base_url}/web/index.html#!/details?id={it['Id']}",
                        "position_order": idx,
                    }
                )
            return out
        finally:
            if close_after:
                await client.aclose()

    async def fetch_next_up(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            return []
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            uid = await self._resolve_user_id(client)
            resp = await client.get(
                f"{self.base_url}/Shows/NextUp",
                headers=self._headers(),
                params={
                    "UserId": uid,
                    "Fields": "Overview,RunTimeTicks,SeriesId,SeasonId,IndexNumber,ParentIndexNumber",
                    "Limit": 50,
                },
            )
            if resp.status_code != 200:
                return []
            out = []
            for idx, it in enumerate(resp.json().get("Items", [])):
                ud = it.get("UserData") or {}
                pos_sec = _ticks_to_seconds(ud.get("PlaybackPositionTicks"))
                run_sec = _ticks_to_seconds(it.get("RunTimeTicks")) or None
                out.append(
                    {
                        "jellyfin_item_id": it["Id"],
                        "series_jellyfin_id": it.get("SeriesId"),
                        "title": it.get("Name", "Untitled"),
                        "series_title": it.get("SeriesName"),
                        "media_type": it.get("Type", "Episode"),
                        "season_number": it.get("ParentIndexNumber"),
                        "episode_number": it.get("IndexNumber"),
                        "overview": it.get("Overview"),
                        "position_seconds": pos_sec,
                        "runtime_seconds": run_sec,
                        "completion_percent": _calc_progress_percent(pos_sec, run_sec, bool(ud.get("Played"))),
                        "last_played_date": ud.get("LastPlayedDate"),
                        "external_url": f"{self.base_url}/web/index.html#!/details?id={it['Id']}",
                        "position_order": idx,
                    }
                )
            return out
        finally:
            if close_after:
                await client.aclose()

    async def fetch_active_sessions(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            return []
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            jf_user_id = self.credentials.get("jellyfin_user_id") or self.config.get("jellyfin_user_id")
            resp = await client.get(f"{self.base_url}/Sessions", headers=self._headers())
            if resp.status_code != 200:
                return []
            sessions = []
            for s in resp.json():
                if jf_user_id and s.get("UserId") != jf_user_id:
                    continue
                now_playing = s.get("NowPlayingItem")
                if not now_playing:
                    continue
                play_state = s.get("PlayState") or {}
                pos_sec = _ticks_to_seconds(play_state.get("PositionTicks"))
                run_sec = _ticks_to_seconds(now_playing.get("RunTimeTicks")) or None
                sessions.append(
                    {
                        "session_id": s.get("Id"),
                        "item_id": now_playing.get("Id"),
                        "title": now_playing.get("Name"),
                        "series_name": now_playing.get("SeriesName"),
                        "season_number": now_playing.get("ParentIndexNumber"),
                        "episode_number": now_playing.get("IndexNumber"),
                        "media_type": now_playing.get("Type"),
                        "client": s.get("Client"),
                        "device_name": s.get("DeviceName"),
                        "play_method": play_state.get("PlayMethod"),
                        "is_paused": bool(play_state.get("IsPaused", False)),
                        "position_seconds": pos_sec,
                        "runtime_seconds": run_sec,
                        "completion_percent": _calc_progress_percent(pos_sec, run_sec, False),
                    }
                )
            return sessions
        except httpx.HTTPError:
            return []
        finally:
            if close_after:
                await client.aclose()

    async def fetch_series_seasons_and_episodes(self, series_id: str, client: Optional[httpx.AsyncClient] = None) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        own = client is None
        http = client or self._make_client(headers=self._headers())
        try:
            uid = await self._resolve_user_id(http)
            s_resp = await http.get(f"{self.base_url}/Shows/{series_id}/Seasons", headers=self._headers(), params={"UserId": uid, "Fields": "Overview"})
            seasons = []
            if s_resp.status_code == 200:
                for s in s_resp.json().get("Items", []):
                    seasons.append(
                        {
                            "jellyfin_item_id": s["Id"],
                            "season_number": int(s.get("IndexNumber") or 0),
                            "title": s.get("Name") or f"Season {s.get('IndexNumber', 1)}",
                            "overview": s.get("Overview"),
                        }
                    )

            e_resp = await http.get(
                f"{self.base_url}/Shows/{series_id}/Episodes",
                headers=self._headers(),
                params={"UserId": uid, "Fields": "Overview,RunTimeTicks,PremiereDate,MediaSources"},
            )
            episodes = []
            if e_resp.status_code == 200:
                for ep in e_resp.json().get("Items", []):
                    if ep.get("LocationType") == "Virtual":
                        continue
                    ud = ep.get("UserData") or {}
                    pos_sec = _ticks_to_seconds(ud.get("PlaybackPositionTicks"))
                    run_sec = _ticks_to_seconds(ep.get("RunTimeTicks")) or None
                    played = bool(ud.get("Played", False))
                    episodes.append(
                        {
                            "jellyfin_item_id": ep["Id"],
                            "season_jellyfin_id": ep.get("SeasonId"),
                            "season_number": int(ep.get("ParentIndexNumber") or 1),
                            "episode_number": int(ep.get("IndexNumber") or 1),
                            "title": ep.get("Name", "Episode"),
                            "overview": ep.get("Overview"),
                            "runtime_seconds": run_sec,
                            "air_date": (ep.get("PremiereDate") or "")[:10] or None,
                            "is_played": played,
                            "position_seconds": pos_sec,
                            "completion_percent": _calc_progress_percent(pos_sec, run_sec, played),
                            "last_played_date": ud.get("LastPlayedDate"),
                            "media_info": _extract_media_info(ep),
                        }
                    )
            return seasons, episodes
        finally:
            if own:
                await http.aclose()

    async def fetch_image(self, item_id: str, kind: str = "Primary", max_width: int = 600) -> Optional[Tuple[bytes, str]]:
        if not self.base_url:
            return None
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            resp = await client.get(
                f"{self.base_url}/Items/{item_id}/Images/{kind}",
                headers=self._headers(),
                params={"maxWidth": max_width, "quality": 90},
            )
            if resp.status_code != 200:
                return None
            return resp.content, resp.headers.get("content-type", "image/jpeg")
        except httpx.HTTPError:
            return None
        finally:
            if close_after:
                await client.aclose()

    async def fetch_library(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            raise ValueError("Jellyfin server URL is required")

        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            jf_user_id = await self._resolve_user_id(client)
            views_resp = await client.get(f"{self.base_url}/Users/{jf_user_id}/Views", headers=self._headers())
            libs: List[Dict[str, Any]] = []
            if views_resp.status_code == 200:
                for v in views_resp.json().get("Items", []):
                    cat = (v.get("CollectionType") or "unknown").lower()
                    if cat in NON_VIDEO_CATEGORIES:
                        continue
                    libs.append(
                        {
                            "external_library_id": v["Id"],
                            "name": v.get("Name", ""),
                            "media_category": cat,
                        }
                    )

            results: List[Dict[str, Any]] = []
            for lib in libs or [{"external_library_id": "", "name": "", "media_category": "unknown"}]:
                start_index = 0
                limit = 200
                while True:
                    params: Dict[str, Any] = {
                        "Recursive": "true",
                        "IncludeItemTypes": "Movie,Series",
                        "Fields": "Overview,Genres,People,RunTimeTicks,PremiereDate,ProductionYear,ParentId,DateCreated,CommunityRating,CriticRating,OfficialRating,Taglines,Studios,ProviderIds,MediaSources",
                        "StartIndex": start_index,
                        "Limit": limit,
                    }
                    if lib["external_library_id"]:
                        params["ParentId"] = lib["external_library_id"]
                    resp = await client.get(f"{self.base_url}/Users/{jf_user_id}/Items", headers=self._headers(), params=params)
                    resp.raise_for_status()
                    payload = resp.json()
                    items = payload.get("Items", [])
                    if not items:
                        break

                    for it in items:
                        item_id = it["Id"]
                        lib_name = lib["name"]
                        jf_type = it.get("Type", "Movie")
                        is_anime = "anime" in lib_name.lower() or any("anime" in g.lower() for g in it.get("Genres", []))
                        media_type = "movie" if jf_type == "Movie" else ("anime" if is_anime else "tv_show")
                        runtime_seconds = _ticks_to_seconds(it.get("RunTimeTicks")) or None

                        user_data = it.get("UserData") or {}
                        pos_seconds = _ticks_to_seconds(user_data.get("PlaybackPositionTicks"))
                        played = bool(user_data.get("Played", False))
                        play_count = int(user_data.get("PlayCount", 0))
                        pct = float(user_data.get("PlayedPercentage") or 0.0)
                        if not pct:
                            pct = _calc_progress_percent(pos_seconds, runtime_seconds, played)

                        directors = [p["Name"] for p in it.get("People", []) if p.get("Type") == "Director" and p.get("Name")]
                        cast = [p["Name"] for p in it.get("People", []) if p.get("Type") == "Actor" and p.get("Name")][:10]
                        studios = [s.get("Name") for s in it.get("Studios", []) if s.get("Name")]
                        taglines = it.get("Taglines") or []

                        seasons_data, episodes_data = ([], [])
                        if jf_type == "Series":
                            seasons_data, episodes_data = await self.fetch_series_seasons_and_episodes(item_id, client=client)

                        results.append(
                            {
                                "external_id": item_id,
                                "external_library_id": lib["external_library_id"] or None,
                                "library_name": lib_name,
                                "media_category": lib["media_category"],
                                "media_type": media_type,
                                "title": it.get("Name", "Untitled"),
                                "original_title": it.get("OriginalTitle"),
                                "description": it.get("Overview"),
                                "release_date": (it.get("PremiereDate") or "")[:10] or None,
                                "date_created": it.get("DateCreated"),
                                "genres": it.get("Genres", []),
                                "runtime_seconds": runtime_seconds,
                                "director": directors[0] if directors else None,
                                "cast_list": cast,
                                "studios": studios,
                                "tagline": taglines[0] if taglines else None,
                                "community_rating": it.get("CommunityRating"),
                                "critic_rating": it.get("CriticRating"),
                                "official_rating": it.get("OfficialRating"),
                                "external_provider_ids": it.get("ProviderIds") or {},
                                "media_info": _extract_media_info(it),
                                "is_anime": is_anime,
                                "played": played,
                                "play_count": play_count,
                                "position_seconds": pos_seconds,
                                "completion_percent": pct,
                                "last_played_date": user_data.get("LastPlayedDate"),
                                "is_favorite": bool(user_data.get("IsFavorite", False)),
                                "seasons": seasons_data,
                                "episodes": episodes_data,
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
