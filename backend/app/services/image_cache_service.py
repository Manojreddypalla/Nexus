"""Bounded image cache with shared in-flight requests; never stores credentials."""
import asyncio
import hashlib
import time
from collections import OrderedDict

from fastapi import Request, Response


class ImageCache:
    def __init__(self, max_bytes=64 * 1024 * 1024, ttl_seconds=3600, clock=None):
        self.max_bytes = max_bytes
        self.ttl_seconds = ttl_seconds
        self.entries = OrderedDict()
        self.size_bytes = 0
        self.locks = {}
        self.clock = clock or time.monotonic

    def _get(self, key):
        entry = self.entries.get(key)
        if entry is None:
            return None
        expires, image = entry
        if expires <= self.clock():
            self.entries.pop(key)
            self.size_bytes -= len(image[0])
            return None
        self.entries.move_to_end(key)
        return image

    async def get_or_fetch(self, key, fetch):
        cached = self._get(key)
        if cached is not None:
            return cached
        lock = self.locks.setdefault(key, asyncio.Lock())
        try:
            async with lock:
                cached = self._get(key)
                if cached is not None:
                    return cached
                image = await fetch()
                if image is not None and len(image[0]) <= self.max_bytes:
                    while self.entries and self.size_bytes + len(image[0]) > self.max_bytes:
                        _, (_, oldest) = self.entries.popitem(last=False)
                        self.size_bytes -= len(oldest[0])
                    self.entries[key] = (self.clock() + self.ttl_seconds, image)
                    self.size_bytes += len(image[0])
                return image
        finally:
            if self.locks.get(key) is lock:
                self.locks.pop(key, None)


image_cache = ImageCache()


def provider_image_key(connection, *parts):
    # Changing the server/credentials must not reuse images from a previous server.
    source = f"{connection.id}|{connection.base_url}|{connection.encrypted_credentials}"
    return (hashlib.sha256(source.encode()).hexdigest(), *parts)


def image_response(image, request: Request):
    content, media_type = image
    etag = f'"{hashlib.sha256(content).hexdigest()}"'
    headers = {"Cache-Control": "private, max-age=3600", "ETag": etag}
    if etag in request.headers.get("if-none-match", "").split(", "):
        return Response(status_code=304, headers=headers)
    return Response(content=content, media_type=media_type, headers=headers)
