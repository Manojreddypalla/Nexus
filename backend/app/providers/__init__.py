from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability
from app.providers.jellyfin import JellyfinProvider
from app.providers.komga import KomgaProvider
from app.providers.steam import SteamProvider

from app.providers.epic import EpicProvider

PROVIDER_REGISTRY = {
    "epic": EpicProvider,
    "steam": SteamProvider,
    "jellyfin": JellyfinProvider,
    "komga": KomgaProvider,
}

__all__ = [
    "BaseProvider",
    "ConnectionTestResult",
    "ProviderCapability",
    "SteamProvider",
    "JellyfinProvider",
    "KomgaProvider",
    "PROVIDER_REGISTRY",
]
