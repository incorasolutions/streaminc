"""The YouTube page's search: yt-dlp's flat search answer → videos (no account, no API key)."""
import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from streaminc_tv import youtube  # noqa: E402

ANSWER = {"entries": [
    {"id": "dQw4w9WgXcQ", "ie_key": "Youtube", "title": "A song", "channel": "Rick", "duration": 213.0, "view_count": 1_234_567},
    {"id": "UCabcdefghijklmnopqrstuv", "ie_key": "YoutubeTab", "title": "A channel"},             # a channel: left out
    {"id": "abcdefghijk", "ie_key": "Youtube", "title": "Live now", "uploader": "News", "live_status": "is_live"},
    {"id": "zyxwvutsrqp", "ie_key": "Youtube", "title": "Soon", "live_status": "is_upcoming"},   # not yet: left out
    {"id": "aaaaaaaaaaa", "ie_key": "Youtube", "title": "Long", "duration": 3725, "view_count": 999}]}


def test_parse():
    got = youtube.parse(ANSWER)
    assert [v["id"] for v in got] == ["dQw4w9WgXcQ", "abcdefghijk", "aaaaaaaaaaa"]
    assert got[0]["duration"] == "3:33" and got[0]["views"] == "1.2M views" and got[0]["channel"] == "Rick"
    assert got[0]["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ" and got[0]["thumb"].endswith("/dQw4w9WgXcQ/hqdefault.jpg")
    assert got[1]["duration"] == "LIVE" and got[1]["channel"] == "News"
    assert got[2]["duration"] == "1:02:05" and got[2]["views"] == "999 views"


def test_search_runs_yt_dlp(tmp_path, monkeypatch):
    seen = []
    def run(cmd, **kw):
        seen.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(ANSWER), stderr="")
    monkeypatch.setattr(youtube, "command", lambda folder: ["yt-dlp"])
    assert len(youtube.search("never gonna", str(tmp_path), run=run)) == 3
    assert seen[0][-1] == "ytsearch30:never gonna" and "--flat-playlist" in seen[0]
    assert youtube.search("  ", str(tmp_path), run=run) == [] and len(seen) == 1
    fail = lambda cmd, **kw: types.SimpleNamespace(returncode=1, stdout="", stderr="ERROR: blocked")
    try:
        youtube.search("x y", str(tmp_path), run=fail)
        raise AssertionError("should fail")
    except RuntimeError as e:
        assert "blocked" in str(e)


def test_trailers_untouched():
    """The YouTube page has its own play call; the trailers' stays as it was."""
    src = open(os.path.join(os.path.dirname(youtube.__file__), "extplayer.py"), encoding="utf-8").read()
    assert "def playTrailer(" in src and "def playYoutube(" in src
    qml = open(os.path.join(os.path.dirname(youtube.__file__), "qml", "TrailerPage.qml"), encoding="utf-8").read()
    assert "player.playTrailer(" in qml and "playYoutube" not in qml
