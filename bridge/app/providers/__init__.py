"""Subtitle services.

* Stremio subtitle add-ons: no code needed. Paste their manifest URL on the bridge setup page
  (Subtitles box), e.g. https://opensubtitles-v3.strem.io/manifest.json
* Your own service: see example_provider.py, then add the class to CUSTOM_PROVIDERS below.
"""
from __future__ import annotations

import re

import httpx

from ..config import settings
from .base import Found, Provider, Query
from .romanian import RegieLive, SubsRo, SubtitrariNoi, TitrariRo
from .stremio import StremioAddon

# Register your own providers here, e.g.:
#   from .my_site import MySiteProvider
#   CUSTOM_PROVIDERS = [MySiteProvider]
CUSTOM_PROVIDERS: list[type[Provider]] = []

__all__ = ["Found", "Provider", "Query", "all_providers", "addon_bases", "CUSTOM_PROVIDERS"]


def addon_bases() -> list[str]:
    out = []
    for line in re.split(r"[\s;]+", settings.subtitle_addons or ""):
        line = line.strip()
        if not line:
            continue
        if line.startswith("stremio://"):
            line = "https://" + line[len("stremio://"):]
        out.append(line.removesuffix("/manifest.json").rstrip("/"))
    return out


_addons: dict[str, StremioAddon] = {}


def all_providers(http: httpx.AsyncClient) -> list[Provider]:
    providers: list[Provider] = []
    for base in addon_bases():
        if base not in _addons:
            _addons[base] = StremioAddon(http, base)
        providers.append(_addons[base])
    enabled = {x.strip().lower() for x in (settings.romanian_sources or "").split(",") if x.strip()}
    builtin = {"regielive": RegieLive, "titrari": TitrariRo, "subtitrarinoi": SubtitrariNoi}
    providers += [cls(http) for key, cls in builtin.items() if key in enabled]
    if settings.subsro_api_key:
        providers.append(SubsRo(http, settings.subsro_api_key))
    providers += [cls(http) for cls in CUSTOM_PROVIDERS]
    return providers
