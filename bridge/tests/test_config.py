import json

import httpx
import pytest

from app import config as cfg
from app import main


def test_file_overrides_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RADARR_URL", "http://env:7878")
    monkeypatch.setenv("TMDB_REGION", "us")
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"radarr_url": "file:7878/", "path_mappings": "/a=/b;/a/c=/d"}))
    s = cfg.load(str(f))
    assert s.radarr_url == "http://file:7878"
    assert s.tmdb_region == "US"  # from env, uppercased
    assert s.map_path("/a/c/x.mkv") == "/d/x.mkv"


def test_save_roundtrip_private(tmp_path):
    f = tmp_path / "sub" / "settings.json"
    s = cfg.Settings()
    cfg.apply(s, {"sonarr_key": "k", "stream_wait_seconds": "60"})
    cfg.save(s, str(f))
    assert oct(f.stat().st_mode)[-3:] == "600"
    assert cfg.load(str(f)).sonarr_key == "k" and cfg.load(str(f)).stream_wait_seconds == 60


def test_bad_mapping_rejected_without_partial_update():
    s = cfg.Settings()
    s.radarr_key = "old"
    with pytest.raises(ValueError):
        cfg.apply(s, {"radarr_key": "new", "path_mappings": "nonsense"})
    assert s.radarr_key == "old"


async def test_save_endpoint_rebuilds_clients(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "CONFIG_FILE", str(tmp_path / "s.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        assert (await c.get("/")).status_code == 200
        r = await c.post("/api/config", json={"radarr_url": "http://r:1", "radarr_key": "abc"})
        assert r.status_code == 200
        assert main.radarr.enabled and main.radarr.base_url == "http://r:1"
        assert (await c.get("/api/config")).json()["values"]["radarr_key"] == "abc"
        r = await c.post("/api/config", json={"path_mappings": "bad"})
        assert r.status_code == 400
    main.settings.radarr_url = main.settings.radarr_key = ""
    main.rebuild_clients()
