from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set
import httpx


class ProviderCapability(str, Enum):
    AUTHENTICATE = "authenticate"
    TEST_CONNECTION = "test_connection"
    FETCH_LIBRARY = "fetch_library"
    FETCH_METADATA = "fetch_metadata"
    FETCH_ARTWORK = "fetch_artwork"
    FETCH_PROGRESS = "fetch_progress"
    FETCH_ACTIVITY = "fetch_activity"
    SYNCHRONIZE = "synchronize"
    DISCONNECT = "disconnect"


@dataclass
class ConnectionTestResult:
    ok: bool
    message: str
    response_time_ms: Optional[int] = None
    version: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)


class BaseProvider(ABC):
    provider_type: str = "base"
    capabilities: Set[ProviderCapability] = set()

    def __init__(self, base_url: Optional[str] = None, credentials: Optional[Dict[str, Any]] = None, config: Optional[Dict[str, Any]] = None, client: Optional[httpx.AsyncClient] = None):
        self.base_url = (base_url or "").rstrip("/")
        self.credentials = credentials or {}
        self.config = config or {}
        self._external_client = client

    def _make_client(self, timeout: float = 15.0, headers: Optional[Dict[str, str]] = None) -> httpx.AsyncClient:
        if self._external_client is not None:
            return self._external_client
        return httpx.AsyncClient(timeout=timeout, headers=headers or {}, follow_redirects=True)

    @abstractmethod
    async def test_connection(self) -> ConnectionTestResult:
        """Verify connectivity and authentication with the provider."""

    @abstractmethod
    async def fetch_library(self) -> List[Dict[str, Any]]:
        """Fetch normalized library items from the provider."""
