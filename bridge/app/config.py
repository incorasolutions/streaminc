"""Configuration.

Values come from environment variables (docker-compose) first, then from
/config/settings.json, which the web setup page at http://SERVER:8787/ writes.
The file wins, so rebuilding or updating the container never loses your settings.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _parse_mappings(raw: str) -> list[tuple[str, str]]:
    """PATH_MAPPINGS="/downloads=/data/downloads;/movies=/data/media/movies".

    Left side: a path as Radarr/Sonarr/qBittorrent report it.
    Right side: where the same folder is mounted inside the bridge container.
    """
    out: list[tuple[str, str]] = []
    for part in raw.replace("\n", ";").split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"Bad PATH_MAPPINGS entry {part!r}, expected remote=local")
        remote, local = part.split("=", 1)
        out.append((remote.strip().rstrip("/") or "/", local.strip().rstrip("/") or "/"))
    # Longest prefix first so nested mappings win.
    out.sort(key=lambda m: len(m[0]), reverse=True)
    return out


@dataclass
class Settings:
    api_key: str = field(default_factory=lambda: _env("BRIDGE_API_KEY"))

    radarr_url: str = field(default_factory=lambda: _env("RADARR_URL").rstrip("/"))
    radarr_key: str = field(default_factory=lambda: _env("RADARR_API_KEY"))
    sonarr_url: str = field(default_factory=lambda: _env("SONARR_URL").rstrip("/"))
    sonarr_key: str = field(default_factory=lambda: _env("SONARR_API_KEY"))

    qbit_url: str = field(default_factory=lambda: _env("QBIT_URL").rstrip("/"))
    qbit_user: str = field(default_factory=lambda: _env("QBIT_USERNAME"))
    qbit_pass: str = field(default_factory=lambda: _env("QBIT_PASSWORD"))
    # qBittorrent >= 5.2: WebUI > API Key. When set, username/password are not used.
    qbit_api_key: str = field(default_factory=lambda: _env("QBIT_API_KEY"))

    tmdb_key: str = field(default_factory=lambda: _env("TMDB_API_KEY"))
    # Country for "In cinemas", "Popular on Netflix…" (ISO code: US, GB, DE, RO…)
    tmdb_region: str = field(default_factory=lambda: _env("TMDB_REGION", "US").upper())
    tmdb_language: str = field(default_factory=lambda: _env("TMDB_LANGUAGE", "en-US"))
    # Stremio subtitle add-ons (manifest URLs, one per line). OpenSubtitles v3 by default.
    subtitle_addons: str = field(default_factory=lambda: _env(
        "SUBTITLE_ADDONS", "https://opensubtitles-v3.strem.io/manifest.json"))
    # Built-in Romanian subtitle sites (comma list): regielive, titrari, subtitrarinoi
    romanian_sources: str = field(default_factory=lambda: _env("ROMANIAN_SOURCES", "regielive,titrari,subtitrarinoi"))
    # Subs.ro official API key (free, from your subs.ro account) — enables the Subs.ro source.
    subsro_api_key: str = field(default_factory=lambda: _env("SUBSRO_API_KEY"))

    # Defaults used when the app adds something new to Radarr/Sonarr.
    # Empty = use the first root folder / quality profile the *arr reports.
    radarr_root: str = field(default_factory=lambda: _env("RADARR_ROOT_FOLDER"))
    radarr_profile: str = field(default_factory=lambda: _env("RADARR_QUALITY_PROFILE"))
    sonarr_root: str = field(default_factory=lambda: _env("SONARR_ROOT_FOLDER"))
    sonarr_profile: str = field(default_factory=lambda: _env("SONARR_QUALITY_PROFILE"))

    path_mappings: list[tuple[str, str]] = field(
        default_factory=lambda: _parse_mappings(_env("PATH_MAPPINGS"))
    )

    # MDBList API key (free, mdblist.com → Preferences → API): Rotten Tomatoes, Metacritic, Letterboxd scores.
    mdblist_key: str = field(default_factory=lambda: _env("MDBLIST_API_KEY"))
    # Subtitle translation (optional): a LibreTranslate server (your own, offline) or an online one with a key.
    # When a title has no Romanian subtitles, the box can show English ones translated by it.
    translate_url: str = field(default_factory=lambda: _env("TRANSLATE_URL").rstrip("/"))
    translate_key: str = field(default_factory=lambda: _env("TRANSLATE_API_KEY"))
    # Watch & burn: Prowlarr2 (burning indexers) grabs with its own download client (the same qBittorrent)
    prowlarr2_url: str = field(default_factory=lambda: _env("PROWLARR2_URL").rstrip("/"))
    prowlarr2_key: str = field(default_factory=lambda: _env("PROWLARR2_API_KEY"))
    burn_category: str = field(default_factory=lambda: _env("BURN_CATEGORY", "streaminc-burn"))
    # the burn download client: "transmission", "deluge" or "qbittorrent" (the bridge's own)
    burn_client: str = field(default_factory=lambda: _env("BURN_CLIENT", "deluge"))
    deluge_url: str = field(default_factory=lambda: _env("DELUGE_URL").rstrip("/"))
    deluge_pass: str = field(default_factory=lambda: _env("DELUGE_PASSWORD"))
    transmission_url: str = field(default_factory=lambda: _env("TRANSMISSION_URL").rstrip("/"))
    transmission_user: str = field(default_factory=lambda: _env("TRANSMISSION_USER"))
    transmission_pass: str = field(default_factory=lambda: _env("TRANSMISSION_PASSWORD"))

    # Live TV: Tvheadend server (e.g. http://192.168.1.20:9981), its user, and the stream profile
    # ("pass" = untouched MPEG-TS; or a transcoding profile such as "webtv-h264-aac-mpegts").
    tvh_url: str = field(default_factory=lambda: _env("TVH_URL").rstrip("/"))
    tvh_user: str = field(default_factory=lambda: _env("TVH_USERNAME"))
    tvh_pass: str = field(default_factory=lambda: _env("TVH_PASSWORD"))
    tvh_profile: str = field(default_factory=lambda: _env("TVH_PROFILE", "pass"))
    # For channels the TV can't decode: "" = automatic (a transcoding profile from Tvheadend), "off", or a name.
    tvh_fallback: str = field(default_factory=lambda: _env("TVH_FALLBACK_PROFILE"))

    # Music add-on: a Subsonic-compatible server (aurral, Navidrome…), e.g. http://192.168.1.20:3001
    music_url: str = field(default_factory=lambda: _env("MUSIC_URL").rstrip("/"))
    music_user: str = field(default_factory=lambda: _env("MUSIC_USERNAME"))
    music_pass: str = field(default_factory=lambda: _env("MUSIC_PASSWORD"))
    # aurral's personal API key: music requests (Get album / Follow artist) go to aurral.
    music_api_key: str = field(default_factory=lambda: _env("MUSIC_API_KEY"))


    # Remote access (optional): the public name of your home (DDNS) and the port your router forwards to 8788.
    remote_host: str = field(default_factory=lambda: _env("REMOTE_HOST"))
    remote_port: str = field(default_factory=lambda: _env("REMOTE_PORT", "8788"))
    # Optional: let the bridge keep a free DuckDNS name pointing at your home (sub-domain + token from duckdns.org).
    duckdns_domain: str = field(default_factory=lambda: _env("DUCKDNS_DOMAIN"))
    duckdns_token: str = field(default_factory=lambda: _env("DUCKDNS_TOKEN"))
    # Optional: your own DDNS provider's update link (No-IP, Dynu, FreeDNS, your router's provider…), called every
    # 5 minutes; {ip} is replaced by your home's public address. Leave empty when your router already updates it.
    ddns_update_url: str = field(default_factory=lambda: _env("DDNS_UPDATE_URL"))

    # App updates from GitHub Releases ("owner/repo"; empty = only the apps that came with the bridge).
    app_updates_repo: str = field(default_factory=lambda: _env("APP_UPDATES_REPO", "incorasolutions/streaminc"))

    # Download quality limit for every source: 720-1080 (default), max1080, 1080, 720 or any.
    quality_range: str = field(default_factory=lambda: _env("QUALITY_RANGE", "720-1080"))
    # Preferred audio language (e.g. "ru" for Russian dubbed): releases that contain it are chosen first. "" = none.
    audio_language: str = field(default_factory=lambda: _env("AUDIO_LANGUAGE", ""))

    # Automatic intro/credits detection: "on" (default) or "off".
    auto_detect: str = field(default_factory=lambda: _env("AUTO_DETECT", "on"))

    # Control: what the bridge and the TV boxes do by themselves (setup page → Control).
    cert_years: int = field(default_factory=lambda: int(_env("CERT_YEARS", "10")))
    cert_renew_days: int = field(default_factory=lambda: int(_env("CERT_RENEW_DAYS", "365")))
    detect_sweep_hours: int = field(default_factory=lambda: int(_env("DETECT_SWEEP_HOURS", "12")))
    metadata_scan_time: str = field(default_factory=lambda: _env("METADATA_SCAN_TIME", "03:30"))
    artfill: str = field(default_factory=lambda: _env("ARTFILL", "on"))
    music_mixes: str = field(default_factory=lambda: _env("MUSIC_MIXES", "on"))
    app_updates_auto: str = field(default_factory=lambda: _env("APP_UPDATES_AUTO", "on"))
    # The secure port: what the bridge listens on (inside its container) and what devices are told to use at home
    # (the host side of the docker-compose mapping, when it differs).
    secure_listen: int = field(default_factory=lambda: int(_env("TLS_PORT", "8788")))
    secure_port: int = field(default_factory=lambda: int(_env("SECURE_PORT", "") or _env("TLS_PORT", "8788")))
    # Who may pair a device from outside your home: invited (only invited people; your own devices pair at home),
    # everyone (your own devices too) or nobody (every device pairs at home, invites included).
    pair_outside: str = field(default_factory=lambda: _env("PAIR_OUTSIDE", "invited"))
    app_updates_source: str = field(default_factory=lambda: _env("APP_UPDATES_SOURCE", "both"))
    app_updates_hold: str = field(default_factory=lambda: _env("APP_UPDATES_HOLD", ""))
    box_os_updates: str = field(default_factory=lambda: _env("BOX_OS_UPDATES", "restart"))
    box_os_update_time: str = field(default_factory=lambda: _env("BOX_OS_UPDATE_TIME", "04:00"))
    box_protect: str = field(default_factory=lambda: _env("BOX_PROTECT", "keep"))
    box_screen: str = field(default_factory=lambda: _env("BOX_SCREEN", "keep"))
    box_protect_restart: str = field(default_factory=lambda: _env("BOX_PROTECT_RESTART", "next"))
    box_retry_seconds: int = field(default_factory=lambda: int(_env("BOX_RETRY_SECONDS", "15")))
    box_cache_gb: int = field(default_factory=lambda: int(_env("BOX_CACHE_GB", "3")))
    box_details_days: int = field(default_factory=lambda: int(_env("BOX_DETAILS_DAYS", "3")))
    box_screensaver: int = field(default_factory=lambda: int(_env("BOX_SCREENSAVER", "10")))
    box_sleep_tv: str = field(default_factory=lambda: _env("BOX_SLEEP_TV", "standby"))
    box_refresh: str = field(default_factory=lambda: _env("BOX_REFRESH", "match"))
    box_tint: str = field(default_factory=lambda: _env("BOX_TINT", "on"))
    box_motion: str = field(default_factory=lambda: _env("BOX_MOTION", "on"))
    box_sounds: str = field(default_factory=lambda: _env("BOX_SOUNDS", "off"))
    box_welcome: str = field(default_factory=lambda: _env("BOX_WELCOME", "on"))
    # v2.0 look: the ideas switched off for every box (comma list of feature keys; empty = all on)
    box_off: str = field(default_factory=lambda: _env("BOX_OFF", ""))
    # Transcoding for slow connections: the bitrate (kbit/s) the apps ask for at home / away; original = the file
    transcode_home: str = field(default_factory=lambda: _env("TRANSCODE_HOME", "original"))
    transcode_away: str = field(default_factory=lambda: _env("TRANSCODE_AWAY", "4000"))
    # Home's Discover rows: their order, "-key" = hidden (empty: the default order, all shown)
    home_rows: str = field(default_factory=lambda: _env("HOME_ROWS", ""))

    # How long a stream request waits for missing pieces before giving up.
    stream_wait_seconds: int = field(
        default_factory=lambda: int(_env("STREAM_WAIT_SECONDS", "900"))
    )

    def map_path(self, remote: str) -> str:
        """Translate a path reported by an *arr / qBittorrent into a local path."""
        if not remote:
            return remote
        norm = remote.replace("\\", "/")
        for src, dst in self.path_mappings:
            if norm == src or norm.startswith(src.rstrip("/") + "/") or src == "/":
                rest = norm[len(src):] if src != "/" else norm
                return (dst.rstrip("/") + "/" + rest.lstrip("/")) if rest.strip("/") else dst
        return norm


# Settings editable from the web page: name -> (env var, kind)
EDITABLE: dict[str, tuple[str, str]] = {
    "api_key": ("BRIDGE_API_KEY", "secret"),
    "radarr_url": ("RADARR_URL", "url"),
    "radarr_key": ("RADARR_API_KEY", "secret"),
    "sonarr_url": ("SONARR_URL", "url"),
    "sonarr_key": ("SONARR_API_KEY", "secret"),
    "qbit_url": ("QBIT_URL", "url"),
    "qbit_api_key": ("QBIT_API_KEY", "secret"),
    "qbit_user": ("QBIT_USERNAME", "str"),
    "qbit_pass": ("QBIT_PASSWORD", "secret"),
    "tmdb_key": ("TMDB_API_KEY", "secret"),
    "tmdb_region": ("TMDB_REGION", "upper"),
    "tmdb_language": ("TMDB_LANGUAGE", "str"),
    "subtitle_addons": ("SUBTITLE_ADDONS", "str"),
    "romanian_sources": ("ROMANIAN_SOURCES", "str"),
    "subsro_api_key": ("SUBSRO_API_KEY", "secret"),
    "radarr_root": ("RADARR_ROOT_FOLDER", "str"),
    "radarr_profile": ("RADARR_QUALITY_PROFILE", "str"),
    "sonarr_root": ("SONARR_ROOT_FOLDER", "str"),
    "sonarr_profile": ("SONARR_QUALITY_PROFILE", "str"),
    "path_mappings": ("PATH_MAPPINGS", "mappings"),
    "stream_wait_seconds": ("STREAM_WAIT_SECONDS", "int"),
    "auto_detect": ("AUTO_DETECT", "str"),
    "mdblist_key": ("MDBLIST_API_KEY", "secret"),
    "translate_url": ("TRANSLATE_URL", "url"),
    "translate_key": ("TRANSLATE_API_KEY", "secret"),
    "prowlarr2_url": ("PROWLARR2_URL", "url"),
    "prowlarr2_key": ("PROWLARR2_API_KEY", "secret"),
    "burn_category": ("BURN_CATEGORY", "str"),
    "burn_client": ("BURN_CLIENT", "str"),
    "deluge_url": ("DELUGE_URL", "url"),
    "deluge_pass": ("DELUGE_PASSWORD", "secret"),
    "transmission_url": ("TRANSMISSION_URL", "url"),
    "transmission_user": ("TRANSMISSION_USER", "str"),
    "transmission_pass": ("TRANSMISSION_PASSWORD", "secret"),
    "tvh_url": ("TVH_URL", "url"),
    "tvh_user": ("TVH_USERNAME", "str"),
    "tvh_pass": ("TVH_PASSWORD", "secret"),
    "tvh_profile": ("TVH_PROFILE", "str"),
    "tvh_fallback": ("TVH_FALLBACK_PROFILE", "str"),
    "music_url": ("MUSIC_URL", "url"),
    "music_user": ("MUSIC_USERNAME", "str"),
    "music_pass": ("MUSIC_PASSWORD", "secret"),
    "music_api_key": ("MUSIC_API_KEY", "secret"),
    "remote_host": ("REMOTE_HOST", "host"),
    "remote_port": ("REMOTE_PORT", "port"),
    "duckdns_domain": ("DUCKDNS_DOMAIN", "str"),
    "duckdns_token": ("DUCKDNS_TOKEN", "secret"),
    "ddns_update_url": ("DDNS_UPDATE_URL", "secret"),
    "quality_range": ("QUALITY_RANGE", "str"),
    "audio_language": ("AUDIO_LANGUAGE", "str"),
    "app_updates_repo": ("APP_UPDATES_REPO", "str"),
    "cert_years": ("CERT_YEARS", "num"),
    "cert_renew_days": ("CERT_RENEW_DAYS", "num"),
    "detect_sweep_hours": ("DETECT_SWEEP_HOURS", "num"),
    "metadata_scan_time": ("METADATA_SCAN_TIME", "time_or_off"),
    "artfill": ("ARTFILL", "onoff"),
    "music_mixes": ("MUSIC_MIXES", "onoff"),
    "app_updates_auto": ("APP_UPDATES_AUTO", "onoff"),
    "secure_listen": ("TLS_PORT", "num"),
    "secure_port": ("SECURE_PORT", "num"),
    "pair_outside": ("PAIR_OUTSIDE", "choice"),
    "app_updates_source": ("APP_UPDATES_SOURCE", "choice"),
    "app_updates_hold": ("APP_UPDATES_HOLD", "platforms"),
    "box_os_updates": ("BOX_OS_UPDATES", "choice"),
    "box_os_update_time": ("BOX_OS_UPDATE_TIME", "time"),
    "box_protect": ("BOX_PROTECT", "choice"),
    "box_protect_restart": ("BOX_PROTECT_RESTART", "choice"),
    "box_screen": ("BOX_SCREEN", "choice"),
    "box_retry_seconds": ("BOX_RETRY_SECONDS", "num"),
    "box_cache_gb": ("BOX_CACHE_GB", "num"),
    "box_details_days": ("BOX_DETAILS_DAYS", "num"),
    "box_screensaver": ("BOX_SCREENSAVER", "num"),
    "box_sleep_tv": ("BOX_SLEEP_TV", "choice"),
    "box_refresh": ("BOX_REFRESH", "choice"),
    "box_tint": ("BOX_TINT", "choice"),
    "box_motion": ("BOX_MOTION", "choice"),
    "box_sounds": ("BOX_SOUNDS", "choice"),
    "box_welcome": ("BOX_WELCOME", "choice"),
    "box_off": ("BOX_OFF", "str"),
    "transcode_home": ("TRANSCODE_HOME", "choice"),
    "transcode_away": ("TRANSCODE_AWAY", "choice"),
    "home_rows": ("HOME_ROWS", "rows"),
}

# Home's Discover rows, in their default order: key -> what it is (rows that come several times, like the
# streaming services, are moved and hidden together)
HOME_ROWS: dict[str, str] = {
    "just_arrived": "Just arrived (new on your server, marked NEW)",
    "this_week": "This week (episodes and movies coming in the next 7 days)",
    "collections": "Complete the collection (films missing from collections you've started)",
    "top10": "Top 10 today",
    "top10_series": "Top 10 series today",
    "cinemas": "In cinemas now",
    "providers": "Popular on … (3 streaming services, a different 3 every day)",
    "because": "Because you watched … (2 titles from your library)",
    "trending_series": "Trending series this week",
    "movie_genres": "Genre movies (3 genres, a different 3 every day)",
    "popular_movies": "Popular movies",
    "popular_series": "Popular series",
    "series_genres": "Genre series (2 genres, a different 2 every day)",
    "decade": "Best of the …s",
    "new_streaming": "New on streaming this week",
    "new_series": "New series",
    "coming_soon": "Coming soon to cinemas",
    "anticipated": "Most anticipated movies",
    "upcoming_series": "Upcoming series",
    "gems": "Hidden gems",
    "airing_today": "New episodes today",
    "classics": "Binge-worthy classics",
    "radarr": "Radarr recommends",
}


def home_rows(value: str) -> list[tuple[str, bool]]:
    """The rows in the chosen order, each (key, shown); rows not mentioned (new ones) are shown: at the end, or first when they come first by default."""
    out, seen = [], set()
    for t in (value or "").split(","):
        t = t.strip()
        key, shown = (t[1:], False) if t.startswith("-") else (t, True)
        if key in HOME_ROWS and key not in seen:
            seen.add(key)
            out.append((key, shown))
    # rows not mentioned follow; those that come before every mentioned row by default (new rows added at the
    # top in a later version, like Just arrived) go first instead
    keys = list(HOME_ROWS)
    first = min((keys.index(k) for k in seen), default=len(keys))
    lead = [(k, True) for k in keys[:first] if k not in seen]
    return lead + out + [(k, True) for k in keys[first:] if k not in seen]

# Control numbers: name -> (default, lowest, highest, what it is)
LIMITS: dict[str, tuple[int, int, int, str]] = {
    "cert_years": (10, 1, 10, "Certificate lifetime (years)"),
    "cert_renew_days": (365, 7, 1825, "Renew before the end (days)"),
    "detect_sweep_hours": (12, 0, 168, "Intro/credits library pass (hours, 0 = off)"),
    "box_retry_seconds": (15, 5, 600, "TV box: retry every (seconds)"),
    "secure_listen": (8788, 1, 65535, "Secure port the bridge listens on"),
    "secure_port": (8788, 1, 65535, "Secure port your devices use at home"),
    "box_cache_gb": (3, 1, 100, "TV box: picture cache (GB)"),
    "box_details_days": (3, 1, 60, "TV box: keep details (days)"),
    "box_screensaver": (10, 0, 240, "TV box: screensaver after (minutes, 0 = off)"),
}
APP_PLATFORMS = ("tv", "phone", "tablet", "windows", "windowsSetup", "linux", "pi")
CHOICES: dict[str, tuple[str, ...]] = {"pair_outside": ("invited", "everyone", "nobody"),
                                      "box_os_updates": ("restart", "install", "off"),
                                      "app_updates_source": ("both", "bridge", "github", "off"),
                                      "box_protect": ("keep", "on", "off"), "box_protect_restart": ("next", "now"),
                                      "box_screen": ("keep", "auto", "720p", "1080p", "2160p"),
                                      "box_sleep_tv": ("standby", "keep"), "box_refresh": ("match", "off"),
                                      "box_tint": ("on", "off"), "box_motion": ("on", "off"), "box_sounds": ("on", "off"), "box_welcome": ("on", "off"),
                                      "transcode_home": ("original", "8000", "4000", "2000", "1000"),
                                      "transcode_away": ("original", "8000", "4000", "2000", "1000")}

CONFIG_FILE = os.environ.get("CONFIG_FILE", "/config/settings.json")


def mappings_to_text(m: list[tuple[str, str]]) -> str:
    return ";".join(f"{a}={b}" for a, b in sorted(m, key=lambda x: x[0]))


def export(s: "Settings") -> dict:
    out = {}
    for name, (_, kind) in EDITABLE.items():
        v = getattr(s, name)
        out[name] = mappings_to_text(v) if kind == "mappings" else v
    return out


def apply(s: "Settings", values: dict) -> None:
    """Validate first, then update the shared settings object in place."""
    clean = {}
    for name, raw in values.items():
        if name not in EDITABLE:
            continue
        kind = EDITABLE[name][1]
        v = "" if raw is None else str(raw).strip()
        if kind == "url":
            v = v.rstrip("/")
            if v and not v.startswith(("http://", "https://")):
                v = "http://" + v
        elif kind == "upper":
            v = v.upper()
        elif kind == "host":  # "https://myhome.duckdns.org:8788/" -> "myhome.duckdns.org"
            v = v.split("://")[-1].split("/")[0].split(":")[0].strip().lower()
        elif kind == "port":
            v = v or "8788"
            if not v.isdigit() or not 1 <= int(v) <= 65535:
                raise ValueError("Remote port must be a number between 1 and 65535")
        elif kind == "int":
            v = int(v or 900)
        elif kind == "num":
            default, lo, hi, label = LIMITS[name]
            try:
                v = int(v) if v != "" else default
            except ValueError:
                raise ValueError(f"{label}: a whole number") from None
            if not lo <= v <= hi:
                raise ValueError(f"{label}: between {lo} and {hi}")
        elif kind in ("time", "time_or_off"):
            v = v.lower() or ("04:00" if kind == "time" else "03:30")
            if not (kind == "time_or_off" and v == "off"):
                h, _, m = v.partition(":")
                if not (h.isdigit() and m.isdigit() and int(h) < 24 and int(m) < 60 and len(m) == 2):
                    raise ValueError(f"{name.replace('_', ' ')}: a time like 04:00" + (" or off" if kind == "time_or_off" else ""))
                v = f"{int(h):02d}:{m}"
        elif kind == "rows":
            bad = [t for t in v.split(",") if t.strip() and t.strip().lstrip("-") not in HOME_ROWS]
            if bad:
                raise ValueError(f"Home rows: unknown {', '.join(bad)}")
            v = ",".join(("" if shown else "-") + k for k, shown in home_rows(v))
            if v == ",".join(HOME_ROWS):
                v = ""                                   # the default: new rows keep appearing in their place
        elif kind == "platforms":
            items = [t.strip() for t in v.split(",") if t.strip()]
            bad = [t for t in items if t not in APP_PLATFORMS]
            if bad:
                raise ValueError(f"Hold back app updates: unknown {', '.join(bad)}")
            v = ",".join(p for p in APP_PLATFORMS if p in items)
        elif kind == "onoff":
            v = "off" if v.lower() in ("off", "false", "0", "no") else "on"
        elif kind == "choice":
            v = v.lower() or CHOICES[name][0]
            if v not in CHOICES[name]:
                raise ValueError(f"{name.replace('_', ' ')}: one of {', '.join(CHOICES[name])}")
        elif kind == "mappings":
            v = _parse_mappings(v)
        clean[name] = v
    for name, v in clean.items():
        setattr(s, name, v)


def load(path: str | None = None) -> "Settings":
    path = path or CONFIG_FILE
    s = Settings()
    if os.path.isfile(path):
        with open(path) as f:
            apply(s, json.load(f))
    return s


def save(s: "Settings", path: str | None = None) -> None:
    path = path or CONFIG_FILE   # read now: tests (and a changed CONFIG_FILE) use their own file
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(export(s), f, indent=2)
    os.chmod(tmp, 0o600)  # contains API keys
    os.replace(tmp, path)


settings = load()
