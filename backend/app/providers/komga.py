import base64
import time
from typing import Any, Dict, List

import httpx

from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability


class KomgaProvider(BaseProvider):
    """Read-only Komga provider respecting Komga's Library -> Series -> Book -> Page hierarchy."""

    provider_type = "komga"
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
        headers = {"Accept": "application/json"}
        api_key = self.credentials.get("api_key")
        username = self.credentials.get("username")
        password = self.credentials.get("password")
        if api_key:
            headers["X-API-Key"] = api_key
        elif username and password:
            token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        return headers

    async def test_connection(self) -> ConnectionTestResult:
        if not self.base_url:
            return ConnectionTestResult(ok=False, message="Komga server URL is required")
        start = time.monotonic()
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            resp = await client.get(f"{self.base_url}/api/v1/libraries")
            elapsed = int((time.monotonic() - start) * 1000)
            if resp.status_code == 401:
                return ConnectionTestResult(ok=False, message="Komga authentication failed (401)", response_time_ms=elapsed)
            resp.raise_for_status()
            libs = resp.json()
            identity = await client.get(f"{self.base_url}/api/v2/users/me")
            account = identity.json() if identity.status_code == 200 else {}
            expected = self.config.get("progress_user_id") or self.config.get("user_id")
            if expected and account.get("id") != expected:
                return ConnectionTestResult(ok=False, message="Komga credentials do not match the configured progress user")
            return ConnectionTestResult(
                ok=True,
                message=f"Connected to Komga ({len(libs)} libraries)",
                response_time_ms=elapsed,
                details={"libraries": [{"id": l["id"], "name": l["name"]} for l in libs],
                         "progress_user": {"id": account.get("id"), "email": account.get("email")},
                         "identity_verified": bool(account.get("id"))},
            )
        except httpx.HTTPError as exc:
            return ConnectionTestResult(ok=False, message=f"Komga connection error: {exc}")
        finally:
            if close_after:
                await client.aclose()

    async def fetch_libraries(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            return []
        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            resp = await client.get(f"{self.base_url}/api/v1/libraries")
            resp.raise_for_status()
            return [
                {"external_library_id": l["id"], "name": l["name"], "media_category": "reading"}
                for l in resp.json()
            ]
        finally:
            if close_after:
                await client.aclose()

    async def fetch_library(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            raise ValueError("Komga server URL is required")

        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            identity = await client.get(f"{self.base_url}/api/v2/users/me")
            if identity.status_code == 200:
                account = identity.json()
                expected = self.config.get("progress_user_id") or self.config.get("user_id")
                if expected and account.get("id") != expected:
                    raise ValueError("Komga credentials do not match the configured progress user")
                self.progress_user = {"id": account.get("id"), "email": account.get("email")}
            elif identity.status_code not in (404, 405):
                identity.raise_for_status()
            libs_resp = await client.get(f"{self.base_url}/api/v1/libraries")
            libs_resp.raise_for_status()
            libs = {l["id"]: l["name"] for l in libs_resp.json()}

            # Optional on older versions. Per-book progress remains the fallback.
            on_deck = {}
            deck_page = 0
            while True:
                try:
                    deck_response = await client.get(f"{self.base_url}/api/v1/books/ondeck", params={"page": deck_page, "size": 100})
                    if deck_response.status_code != 200:
                        break
                    deck_data = deck_response.json()
                    for book in deck_data.get("content", []):
                        on_deck[book.get("seriesId")] = book["id"]
                    if deck_data.get("last", True) or not deck_data.get("content"):
                        break
                    deck_page += 1
                except httpx.HTTPError:
                    break

            results: List[Dict[str, Any]] = []
            page = 0
            while True:
                # Prefer POST /api/v1/series/list (current Komga API), fallback to GET /api/v1/series
                resp = await client.post(
                    f"{self.base_url}/api/v1/series/list",
                    params={"page": page, "size": 100},
                    json={},
                )
                if resp.status_code in (404, 405):
                    resp = await client.get(f"{self.base_url}/api/v1/series", params={"page": page, "size": 100})
                resp.raise_for_status()
                data = resp.json()
                content = data.get("content", [])
                if not content:
                    break

                for s in content:
                    sid = s["id"]
                    lib_id = s.get("libraryId", "")
                    lib_name = libs.get(lib_id, "")
                    meta = s.get("metadata") or {}
                    book_metadata = s.get("booksMetadata") or {}
                    authors = meta.get("authors") or book_metadata.get("authors") or []
                    subtype = "comic" if "comic" in lib_name.lower() else "manga"

                    books: List[Dict[str, Any]] = []
                    b_page = 0
                    while True:
                        b_resp = await client.post(
                            f"{self.base_url}/api/v1/books/list",
                            params={"page": b_page, "size": 100, "sort": "metadata.numberSort,asc"},
                            json={"condition": {"seriesId": {"operator": "is", "value": sid}}},
                        )
                        if b_resp.status_code in (404, 405):
                            b_resp = await client.get(f"{self.base_url}/api/v1/series/{sid}/books", params={"page": b_page, "size": 100})
                        b_resp.raise_for_status()
                        b_data = b_resp.json()
                        b_items = b_data.get("content", [])
                        if not b_items:
                            break
                        for b in b_items:
                            b_meta = b.get("metadata") or {}
                            b_media = b.get("media") or {}
                            rp = b.get("readProgress") or {}
                            books.append(
                                {
                                    "komga_book_id": b["id"],
                                    "number": str(b_meta.get("number") or b.get("number") or "1"),
                                    "sort_number": float(b_meta.get("numberSort") or 1.0),
                                    "title": b_meta.get("title") or b.get("name") or "Book",
                                    "page_count": int(b_media.get("pagesCount") or 0),
                                    "release_date": b_meta.get("releaseDate"),
                                    "cover_url": f"{self.base_url}/api/v1/books/{b['id']}/thumbnail",
                                    "completed": bool(rp.get("completed", False)),
                                    "progress_known": "readProgress" in b or b["id"] == on_deck.get(sid),
                                    "page": int(rp.get("page", 0)),
                                    "last_read_at": rp.get("readDate"),
                                }
                            )
                        if b_data.get("last", True):
                            break
                        b_page += 1

                    books_count = int(s.get("booksCount") or len(books))
                    books_read = int(s.get("booksReadCount") or sum(1 for b in books if b["completed"]))
                    books_in_progress = int(s.get("booksInProgressCount") or 0)
                    total_pages = sum(b["page_count"] for b in books)

                    if books_count > 0 and books_read >= books_count:
                        reading_status = "completed"
                    elif books_read > 0 or books_in_progress > 0:
                        reading_status = "reading"
                    elif books_count > 0 and len(books) == books_count and all(b["progress_known"] for b in books):
                        reading_status = "unread"
                    else:
                        reading_status = "unknown"

                    results.append(
                        {
                            "external_id": sid,
                            "on_deck_book_id": on_deck.get(sid),
                            "external_library_id": lib_id or None,
                            "media_type": subtype,
                            "title": meta.get("title") or s.get("name") or "Untitled Series",
                            "description": meta.get("summary") or book_metadata.get("summary"),
                            "release_date": book_metadata.get("releaseDate"),
                            "genres": meta.get("genres") or [],
                            "publisher": meta.get("publisher"),
                            "author": ", ".join(dict.fromkeys(a["name"] for a in authors if a.get("name") and a.get("role", "").lower() == "writer")),
                            "artist": ", ".join(dict.fromkeys(a["name"] for a in authors if a.get("name") and a.get("role", "").lower() in ("penciller", "inker", "colorist", "artist"))),
                            "date_created": s.get("created"),
                            "publication_status": meta.get("status"),
                            "reading_status": reading_status,
                            "total_books": books_count,
                            "total_pages": total_pages,
                            "books_completed": books_read,
                            "komga_library_id": lib_id,
                            "komga_library_name": lib_name,
                            "cover_url": f"{self.base_url}/api/v1/series/{sid}/thumbnail",
                            "external_url": f"{self.base_url}/series/{sid}",
                            "books": books,
                            "raw": s,
                        }
                    )

                if data.get("last", True):
                    break
                page += 1

            return results
        finally:
            if close_after:
                await client.aclose()
