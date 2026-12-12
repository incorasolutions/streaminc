"""Subtitles translated on the fly through a LibreTranslate server (optional add-on)."""
import json

import httpx

from app import translate as T

SRT = "1\n00:00:01,000 --> 00:00:02,000\nHello there\n\n2\n00:00:03,000 --> 00:00:04,500\nTwo\nlines\n"


async def test_translates_text_keeps_timings(monkeypatch, tmp_path):
    monkeypatch.setattr(T.settings, "translate_url", "http://lt")
    monkeypatch.setattr(T.settings, "translate_key", "k")
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        return httpx.Response(200, json={"translatedText": [x.upper() for x in body["q"]]})
    cache = tmp_path / "x.ro.srt"
    out = await T.srt(SRT, "en", "ro", str(cache), transport=httpx.MockTransport(handler))
    assert "00:00:03,000 --> 00:00:04,500\nTWO\nLINES" in out and "00:00:01,000 --> 00:00:02,000\nHELLO THERE" in out
    assert seen[0]["source"] == "en" and seen[0]["target"] == "ro" and seen[0]["api_key"] == "k"
    # cached: no second request
    assert await T.srt(SRT, "en", "ro", str(cache), transport=httpx.MockTransport(handler)) == out and len(seen) == 1
    assert T.enabled()
