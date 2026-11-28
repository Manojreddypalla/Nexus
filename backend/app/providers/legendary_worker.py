# SPDX-License-Identifier: GPL-3.0-only
"""Isolated Legendary JSON worker. Tokens travel over stdin/stdout, never argv or files.

This module and Legendary are GPL-3.0. The Nexus adapter communicates with this
short-lived process over a JSON protocol. No launcher, installs, or save downloads.
"""
import json
import logging
import sys
import time
from datetime import datetime, timedelta, timezone

from legendary.api.egs import EPCAPI
from legendary.models.exceptions import InvalidCredentialsError
from requests.exceptions import HTTPError, RequestException


def optional(call, unavailable, name):
    try:
        return call()
    except (RequestException, ValueError, KeyError):
        unavailable.append(name)
        return None


def run(payload):
    deadline = time.monotonic() + 510
    api = EPCAPI(timeout=15)
    try:
        operation = payload["operation"]
        if operation == "login_url":
            return {"url": api.get_auth_url()}
        session = dict(payload.get("credentials") or {})
        if operation == "authorize":
            session = api.start_session(authorization_code=payload["code"])
        elif operation == "session":
            expires = session.get("expires_at")
            valid = False
            if expires:
                valid = datetime.fromisoformat(expires.replace("Z", "+00:00")) > datetime.now(timezone.utc) + timedelta(minutes=5)
            if not valid:
                if not session.get("refresh_token"):
                    raise InvalidCredentialsError("Missing refresh token")
                refreshed = api.start_session(refresh_token=session["refresh_token"])
                session.update(refreshed)
            else:
                try:
                    session = api.resume_session(session)
                except InvalidCredentialsError:
                    session.update(api.start_session(refresh_token=session["refresh_token"]))
        else:
            session = api.resume_session(session)
        expected = payload.get("account_id")
        if expected and session.get("account_id") != expected:
            return {"error": "account_mismatch", "message": "Sign in to the Epic account already connected to Nexus."}
        unavailable = []
        if operation in ("authorize", "session"):
            account = {"id": session["account_id"], "display_name": session.get("displayName") or session.get("display_name")}
            def profile():
                r = api.session.get(f"https://{api._oauth_host}/account/api/public/account/{session['account_id']}", timeout=15)
                r.raise_for_status()
                return r.json()
            info = optional(profile, unavailable, "account_profile") or {}
            account.update({"display_name": info.get("displayName") or account["display_name"],
                            "created_at": info.get("registrationDate"), "profile_picture": None,
                            "country": info.get("country"), "preferred_language": info.get("preferredLanguage")})
            return {"credentials": session, "account": account}

        # Legendary supplies authenticated pagination and catalog retrieval.
        records = api.get_library_items(include_metadata=True)
        assets = optional(api.get_game_assets, unavailable, "game_versions") or []
        record_apps = {x.get("appName") for x in records}
        records.extend({"appName": x["appName"], "namespace": x["namespace"], "catalogItemId": x["catalogItemId"]}
                       for x in assets if x.get("appName") and x["appName"] not in record_apps)
        entitlements = optional(api.get_user_entitlements_full, unavailable, "entitlements")
        def playtime():
            r = api.session.get(f"https://{api._library_host}/library/api/public/playtime/account/{session['account_id']}/all", timeout=15)
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, list):
                raise ValueError("Unexpected playtime response")
            return data
        times = optional(playtime, unavailable, "historical_playtime")
        cache = payload.get("catalog_cache") or {}
        achievement_cache = payload.get("achievement_cache") or {}
        catalogs = {}
        achievements = {}
        fetched = {"catalog": {}, "achievements": {}}
        seen = set()
        for record in records:
            app = record.get("appName")
            namespace, item = record.get("namespace"), record.get("catalogItemId")
            if not app or not namespace or not item or app in seen or namespace == "ue":
                continue
            seen.add(app)
            cached = cache.get(app) or {}
            catalog = cached.get("data")
            fetched["catalog"][app] = cached.get("fetched_at")
            if not catalog and time.monotonic() < deadline:
                catalog = optional(lambda: api.get_game_info(namespace, item), unavailable, f"metadata:{app}")
                if catalog:
                    fetched["catalog"][app] = datetime.now(timezone.utc).isoformat()
            elif not catalog:
                unavailable.append("metadata_time_budget")
            if not catalog:
                fallback = (payload.get("catalog_fallback") or {}).get(app) or {}
                catalog = fallback.get("data")
                fetched["catalog"][app] = fallback.get("fetched_at")
            catalogs[app] = catalog or {}
            cached_achievements = achievement_cache.get(app) or {}
            if payload.get("fetch_achievements") and cached_achievements:
                achievements[app] = cached_achievements["data"]
                fetched["achievements"][app] = cached_achievements["fetched_at"]
            elif payload.get("fetch_achievements") and time.monotonic() < deadline:
                def game_achievements():
                    data = api.get_game_achievements_user(namespace)
                    if data.get("errors"):
                        raise ValueError("Achievement API not available for this game")
                    return data
                achievements[app] = optional(game_achievements, unavailable, f"achievements:{app}")
                if achievements[app]:
                    fetched["achievements"][app] = datetime.now(timezone.utc).isoformat()
            elif payload.get("fetch_achievements"):
                unavailable.append("achievements_time_budget")
        cloud = None
        if payload.get("fetch_cloud_metadata"):
            data = optional(api.get_user_cloud_saves, unavailable, "cloud_save_metadata")
            # Signed URLs are credentials; keep only names/sizes/dates.
            if isinstance(data, dict):
                files = data.get("files")
                if isinstance(files, dict):
                    cloud = [{"filename": name, **{k: v for k, v in metadata.items() if k in ("lastModified", "size", "hash")}} for name, metadata in files.items() if isinstance(metadata, dict)]
                elif isinstance(files, list):
                    cloud = [{k: v for k, v in x.items() if k in ("filename", "lastModified", "size", "hash")} for x in files if isinstance(x, dict)]
                else:
                    unavailable.append("cloud_save_metadata_format")
        return {"records": records, "catalogs": catalogs, "assets": assets,
                "playtime": times, "entitlements": entitlements, "achievements": achievements,
                "cloud_metadata": cloud, "fetched_at": fetched, "unavailable": sorted(set(unavailable))}
    finally:
        api.session.close()
        api.unauth_session.close()


def main():
    # Upstream error logs may include OAuth responses. Never forward these logs.
    logging.disable(logging.CRITICAL)
    start, cpu = time.monotonic(), time.process_time()
    try:
        result = run(json.load(sys.stdin))
    except InvalidCredentialsError:
        result = {"error": "reauthentication_required", "message": "Epic authentication expired or was rejected. Reauthenticate through Epic."}
    except HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        result = {"error": "reauthentication_required" if status == 401 else "provider_unavailable", "message": f"Epic request failed (HTTP {status}). Retry later or reconnect if authentication expired."}
    except Exception:
        result = {"error": "provider_unavailable", "message": "Epic request failed. Existing games have been preserved. Retry later."}
    metrics = {"elapsed_seconds": round(time.monotonic() - start, 3), "cpu_seconds": round(time.process_time() - cpu, 3), "peak_rss_bytes": None}
    try:
        import resource
        metrics["peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    except ImportError:
        pass
    result["resource_metrics"] = metrics
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
