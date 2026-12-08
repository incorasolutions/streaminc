"""Control (what the bridge and the TV boxes do by themselves) and the activity log."""
import pytest
from fastapi.testclient import TestClient

from app import activity, config as cfg, main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    for k in cfg.EDITABLE:                      # put every setting back afterwards
        monkeypatch.setattr(main.settings, k, getattr(main.settings, k))
    with TestClient(main.app) as c:
        yield c


def test_control_values_are_checked():
    s = cfg.Settings()
    cfg.apply(s, {"cert_years": "2", "cert_renew_days": "60", "box_os_updates": "INSTALL", "box_os_update_time": "3:05",
                  "metadata_scan_time": "off", "artfill": "no", "box_retry_seconds": ""})
    assert (s.cert_years, s.cert_renew_days, s.box_os_updates, s.box_os_update_time) == (2, 60, "install", "03:05")
    assert (s.metadata_scan_time, s.artfill, s.box_retry_seconds) == ("off", "off", 15)
    for bad in ({"cert_years": "11"}, {"box_os_updates": "sometimes"}, {"box_os_update_time": "25:00"},
                {"box_cache_gb": "lots"}, {"metadata_scan_time": "4"}):
        with pytest.raises(ValueError):
            cfg.apply(cfg.Settings(), bad)


def test_activity_log_keeps_the_newest(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(activity, "MAX", 10)
    for i in range(30):
        activity.log("bridge" if i % 2 else "Living room box", "test", f"entry {i}", "warning" if i == 29 else "info")
    items = activity.recent(100)
    assert len(items) <= 12 and items[0]["text"] == "entry 29"
    assert [e["text"] for e in activity.recent(5, source="bridge")][:2] == ["entry 29", "entry 27"]
    assert [e["text"] for e in activity.recent(5, level="warning")] == ["entry 29"]
    assert set(activity.sources()) == {"bridge", "Living room box"}


def test_control_endpoints_and_box_reports(client):
    r = client.post("/api/config", json={"box_os_updates": "off", "box_os_update_time": "02:30", "box_retry_seconds": "30",
                                         "cert_years": "5"})
    assert r.status_code == 200
    c = client.get("/api/box/control").json()
    assert c == {"osUpdates": "off", "osUpdateTime": "02:30", "protect": "keep", "protectRestart": "next", "screen": "keep",
                 "retrySeconds": 30, "cacheGb": 3, "detailsDays": 3}
    assert main.authority().cert_days == 5 * 365
    client.post("/api/log", json={"kind": "connection", "text": "Connected (away)"},
                headers={"X-Streaminc-Device": "Living room box"})
    items = client.get("/api/log").json()["items"]
    assert items[0]["source"] == "Living room box" and items[0]["text"] == "Connected (away)"
    saved = next(e for e in items if e["kind"] == "settings")
    assert "box_os_updates = off" in saved["text"] and "cert_years = 5" in saved["text"]
    assert client.post("/api/config", json={"box_os_update_time": "later"}).status_code == 400


def test_home_rows_order_and_hidden():
    s = cfg.Settings()
    cfg.apply(s, {"home_rows": "radarr, -top10,gems"})
    assert s.home_rows.startswith("radarr,-top10,gems,top10_series,") and s.home_rows.count(",") == len(cfg.HOME_ROWS) - 1
    cfg.apply(s, {"home_rows": ",".join(cfg.HOME_ROWS)})
    assert s.home_rows == ""                                    # the default is stored as empty
    with pytest.raises(ValueError):
        cfg.apply(s, {"home_rows": "top10,bogus"})


def test_home_rows_applied_per_request(monkeypatch):
    data = {"hero": [], "date": "x", "rows": [
        {"key": "top10", "title": "Top 10 today", "items": [1]},
        {"key": "providers", "title": "Popular on A", "items": [1]},
        {"key": "providers", "title": "Popular on B", "items": [1]},
        {"key": "gems", "title": "Hidden gems", "items": [1]},
        {"key": "radarr", "title": "Radarr recommends", "items": [1]}]}
    monkeypatch.setattr(main.settings, "home_rows", "")
    assert [r["title"] for r in main._arrange_home(data)["rows"]] == ["Top 10 today", "Popular on A", "Popular on B",
                                                                    "Hidden gems", "Radarr recommends"]
    monkeypatch.setattr(main.settings, "home_rows", "gems,providers,-top10")
    out = main._arrange_home(data)["rows"]
    assert [r["title"] for r in out] == ["Hidden gems", "Popular on A", "Popular on B", "Radarr recommends"]
    assert "key" not in out[0] and data["rows"][0]["key"] == "top10"      # the cached copy is untouched


def test_every_home_row_has_a_known_key():
    import re
    src = open(main.discovery.__file__).read()
    keys = re.findall(r'@row\("(\w+)"', src)
    assert keys and set(keys) == set(cfg.HOME_ROWS) and len(keys) == len(cfg.HOME_ROWS)
