from app.providers.base import BaseProvider, ConnectionTestResult, ProviderCapability
from app.providers.jellyfin import JellyfinProvider
from app.providers.komga import KomgaProvider
from app.providers.steam import SteamProvider

PROVIDER_REGISTRY = {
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
