import base64
import time
from typing import Any, Dict, List

import httpx

from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability


class KomgaProvider(BaseProvider):
    """Read-only Komga provider respecting Komga's Library -> Series -> Book hierarchy."""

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
            return ConnectionTestResult(
                ok=True,
                message=f"Connected to Komga ({len(libs)} libraries)",
                response_time_ms=elapsed,
                details={"libraries": [{"id": l["id"], "name": l["name"]} for l in libs]},
            )
        except httpx.HTTPError as exc:
            return ConnectionTestResult(ok=False, message=f"Komga connection error: {exc}")
        finally:
            if close_after:
                await client.aclose()

    async def fetch_library(self) -> List[Dict[str, Any]]:
        if not self.base_url:
            raise ValueError("Komga server URL is required")

        client = self._make_client(headers=self._headers())
        close_after = self._external_client is None
        try:
            libs_resp = await client.get(f"{self.base_url}/api/v1/libraries")
            libs_resp.raise_for_status()
            libs = {l["id"]: l["name"] for l in libs_resp.json()}
            selected_libs = set(self.config.get("libraries") or [])

            results: List[Dict[str, Any]] = []
            page = 0
            while True:
                resp = await client.get(
                    f"{self.base_url}/api/v1/series",
                    params={"page": page, "size": 100},
                )
                resp.raise_for_status()
                data = resp.json()
                content = data.get("content", [])
                if not content:
                    break

                for s in content:
                    sid = s["id"]
                    lib_id = s.get("libraryId", "")
                    lib_name = libs.get(lib_id, "")
                    if selected_libs and lib_id not in selected_libs and lib_name not in selected_libs:
                        continue

                    meta = s.get("metadata") or {}
                    subtype = "comic" if "comic" in lib_name.lower() else "manga"

                    # Fetch books for this series with pagination
                    books: List[Dict[str, Any]] = []
                    b_page = 0
                    while True:
                        b_resp = await client.get(
                            f"{self.base_url}/api/v1/series/{sid}/books",
                            params={"page": b_page, "size": 100},
                        )
                        if b_resp.status_code != 200:
                            break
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
                    else:
                        reading_status = "plan_to_read"

                    results.append(
                        {
                            "external_id": sid,
                            "media_type": subtype,
                            "title": meta.get("title") or s.get("name") or "Untitled Series",
                            "description": meta.get("summary"),
                            "genres": meta.get("genres") or [],
                            "publisher": meta.get("publisher"),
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
