"""Epic adapter using an isolated, short-lived Legendary process."""
import asyncio
import json
import sys
from datetime import datetime, timezone

from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability


class EpicError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class EpicProvider(BaseProvider):
    provider_type = "epic"
    capabilities = {ProviderCapability.AUTHENTICATE, ProviderCapability.TEST_CONNECTION,
                    ProviderCapability.FETCH_LIBRARY, ProviderCapability.FETCH_METADATA,
                    ProviderCapability.FETCH_ARTWORK, ProviderCapability.SYNCHRONIZE,
                    ProviderCapability.DISCONNECT}

    async def worker(self, operation, **kwargs):
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "app.providers.legendary_worker",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        payload = {"operation": operation, "credentials": self.credentials,
                   "account_id": self.config.get("account", {}).get("id"), **kwargs}
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(json.dumps(payload).encode()), timeout=600 if operation == "library" else 40)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            raise EpicError("timeout", "Epic synchronization timed out. Existing games are preserved; retry later.")
        except BaseException:
            process.kill()
            await process.wait()
            raise
        if process.returncode:
            raise EpicError("worker_unavailable", "Legendary worker could not start. Check the installed backend dependencies.")
        try:
            result = json.loads(stdout)
        except ValueError:
            raise EpicError("worker_unavailable", "Legendary returned an invalid response.")
        if result.get("error"):
            raise EpicError(result["error"], result["message"])
        return result

    async def prepare(self):
        result = await self.worker("session")
        self.credentials = result["credentials"]
        self.account = result["account"]
        return result

    async def test_connection(self):
        try:
            result = await self.prepare()
            return ConnectionTestResult(ok=True, message="Epic account verified", details={"account": result["account"]})
        except EpicError as exc:
            return ConnectionTestResult(ok=False, message=str(exc), details={"authentication_status": exc.code})

    async def fetch_library(self):
        result = await self.worker("library", catalog_cache=getattr(self, "catalog_cache", {}),
                                   catalog_fallback=getattr(self, "catalog_fallback", {}),
                                   achievement_cache=getattr(self, "achievement_cache", {}),
                                   fetch_achievements=self.config.get("fetch_achievements", True),
                                   fetch_cloud_metadata=self.config.get("fetch_cloud_metadata", False))
        self.sync_details = {"unavailable": result.get("unavailable", []),
                             "cloud_save_metadata": result.get("cloud_metadata"),
                             "resource_metrics": result.get("resource_metrics")}
        times = {x.get("artifactId"): x for x in result.get("playtime") or []}
        assets = {x.get("appName"): x for x in result.get("assets") or []}
        entries = []
        seen = set()
        for record in result["records"]:
            app = record.get("appName")
            if not app or app in seen or record.get("namespace") == "ue":
                continue
            seen.add(app)
            meta = result["catalogs"].get(app) or {}
            # DLC is retained as ownership metadata, not inflated into the game count.
            categories = {x.get("path") for x in (meta.get("categories") or [])}
            if (meta.get("mainGameItem") and "addons/launchable" not in categories) or categories.intersection({"digitalextras", "plugins", "plugins/engine"}):
                continue
            title = meta.get("title") or record.get("productName") or app
            attributes = meta.get("customAttributes") or {}
            def attribute(*names):
                return next((attributes[name].get("value") for name in names if isinstance(attributes.get(name), dict) and attributes[name].get("value")), None)
            images = meta.get("keyImages") or []
            def art(types):
                return next((x.get("url") for t in types for x in images if x.get("type") == t and str(x.get("url", "")).startswith("https://")), None)
            play = times.get(app)
            seconds = int(play["totalTime"]) if play and play.get("totalTime") is not None else None
            if seconds is not None and seconds < 0:
                seconds = None
            dlc = [x for x in result["records"] if ((result["catalogs"].get(x.get("appName")) or {}).get("mainGameItem") or {}).get("id") == record.get("catalogItemId")]
            entries.append({
                "external_id": app, "media_type": "game", "title": title,
                "description": meta.get("description") or meta.get("longDescription"),
                "developer": meta.get("developer") or attribute("com.epicgames.app.developerName", "developerName"),
                "publisher": meta.get("publisher") or attribute("com.epicgames.app.publisherName", "publisherName"),
                "release_date": meta.get("releaseDate"),
                "genres": [],  # Store categories are not automatically genres.
                "cover_url": art(("DieselGameBoxTall", "OfferImageTall", "Thumbnail")),
                "banner_url": art(("DieselGameBox", "OfferImageWide")),
                "icon_url": art(("DieselGameBoxLogo", "Thumbnail")),
                "screenshots": [x["url"] for x in images if x.get("type") == "Screenshot" and str(x.get("url", "")).startswith("https://")],
                "external_url": "https://store.epicgames.com/p/" + meta["productSlug"] if meta.get("productSlug") else None,
                "playtime_seconds": seconds, "last_played_at": play.get("lastPlayed") if play else None,
                "acquired_at": record.get("acquisitionDate") or record.get("acquiredDate"),
                "namespace": record.get("namespace"), "catalog_item_id": record.get("catalogItemId"),
                "raw": {"catalog": meta, "library": record, "dlc": dlc,
                        "catalog_fetched_at": result.get("fetched_at", {}).get("catalog", {}).get(app),
                        "achievements_fetched_at": result.get("fetched_at", {}).get("achievements", {}).get(app),
                        "entitlements": [x for x in result.get("entitlements") or [] if x.get("catalogItemId") == record.get("catalogItemId")],
                        "asset": assets.get(app), "playtime": play,
                        "achievements": result.get("achievements", {}).get(app)},
            })
        return entries
