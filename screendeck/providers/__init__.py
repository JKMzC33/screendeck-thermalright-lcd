"""Provider factory."""
from __future__ import annotations

from .base import Provider, ProviderHub
from .docker import DockerProvider
from .http import HttpProvider
from .images import ImagesProvider
from .immich import ImmichProvider
from .jellyfin import JellyfinProvider
from .system import SystemProvider
from .weather import WeatherProvider

TYPES = {
    "system": SystemProvider,
    "docker": DockerProvider,
    "http": HttpProvider,
    "images": ImagesProvider,
    "immich": ImmichProvider,
    "jellyfin": JellyfinProvider,
    "weather": WeatherProvider,
}


def build_providers(cfg: dict) -> ProviderHub:
    """cfg is the `providers` list from the app config."""
    providers: list[Provider] = []
    for item in cfg or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type", "")).lower()
        name = str(item.get("name") or kind)
        klass = TYPES.get(kind)
        if klass is None:
            raise ValueError(f"unknown provider type: {kind} (known: {', '.join(sorted(TYPES))})")
        providers.append(klass(name, item))
    return ProviderHub(providers)


__all__ = ["Provider", "ProviderHub", "build_providers", "TYPES"]
