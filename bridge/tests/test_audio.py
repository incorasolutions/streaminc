"""Preferred audio language: releases with that audio (e.g. Russian dub) are recognised and chosen first."""
from app import audio, main, quality


def row(title, langs=(), seeders=50, quality_name="WEBDL-1080p", approved=True):
    return {"title": title, "languages": list(langs), "seeders": seeders, "quality": quality_name, "protocol": "torrent",
            "approved": approved}


def test_languages_from_arr_and_name():
    assert audio.languages(row("Wanted.2008.1080p.BluRay.RUS.MVO.ENG.x264")) == ["ru", "en"]
    assert audio.languages(row("Wanted 2008 1080p", langs=["Russian"])) == ["ru"]
    assert audio.dubbed(row("Wanted.2008.1080p.Dub.RUS")) and audio.dubbed(row("Film.2020.MVO.1080p"))
    assert not audio.dubbed(row("Dubai.Bling.S01E01.1080p"))           # "Dub" inside a word isn't a dub
    assert audio.languages(row("Sound.of.Russia.2019.1080p")) == []     # a word in the title isn't a language tag


def test_preferred_audio_wins_within_quality_limit():
    rows = [row("Wanted.2008.1080p.BluRay.x264", seeders=900),
            row("Wanted.2008.1080p.WEB.RUS.DUB", seeders=40),
            row("Wanted.2008.2160p.RUS.DUB", quality_name="Bluray-2160p", seeders=500)]
    best = quality.pick(rows, "720-1080", prefer=lambda r: audio.matches(r, "ru"))
    assert best["title"] == "Wanted.2008.1080p.WEB.RUS.DUB"            # the dub, but not the 4K one (limit)
    # no preference: the best-seeded one, as before
    assert quality.pick(rows, "720-1080")["title"] == "Wanted.2008.1080p.BluRay.x264"
    # nobody has the dub: still downloads the best other one
    only = [rows[0]]
    assert quality.pick(only, "720-1080", prefer=lambda r: audio.matches(r, "ru"))["title"] == rows[0]["title"]


def test_release_list_marks_and_sorts(monkeypatch):
    monkeypatch.setattr(main.settings, "audio_language", "ru")
    raw = [{"guid": "a", "title": "Wanted.2008.1080p.x264", "seeders": 900, "approved": True, "protocol": "torrent"},
           {"guid": "b", "title": "Wanted.2008.1080p.RUS.MVO", "seeders": 10, "approved": True, "protocol": "torrent"}]
    rows = main.sort_releases([main.release_row(r) for r in raw])
    assert [r["guid"] for r in rows] == ["b", "a"]
    assert rows[0]["preferredAudio"] and rows[0]["audio"] == ["Russian"] and rows[0]["dubbed"]
    monkeypatch.setattr(main.settings, "audio_language", "")
    rows = main.sort_releases([main.release_row(r) for r in raw])
    assert [r["guid"] for r in rows] == ["a", "b"]
