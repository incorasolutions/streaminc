import httpx

from app import chapters as chap
from app import main, streaming


def vid(eid: int) -> bytes:
    return eid.to_bytes((eid.bit_length() + 7) // 8, "big")


def vsize(n: int) -> bytes:
    return bytes([0x08]) + n.to_bytes(4, "big")  # 5-byte EBML size


def el(eid: int, data: bytes) -> bytes:
    return vid(eid) + vsize(len(data)) + data


def uint(eid: int, v: int) -> bytes:
    return el(eid, v.to_bytes(8, "big"))


def atom(start_s: float, title: str, end_s: float | None = None) -> bytes:
    body = uint(chap.TIME_START, int(start_s * 1e9))
    if end_s is not None:
        body += uint(chap.TIME_END, int(end_s * 1e9))
    body += el(chap.DISPLAY, el(chap.STRING, title.encode()))
    return el(chap.ATOM, body)


def chapters_el(*atoms: bytes) -> bytes:
    return el(chap.CHAPTERS, el(chap.EDITION, uint(chap.EDITION_DEFAULT, 1) + b"".join(atoms)))


HEADER = el(0x1A45DFA3, el(0x4282, b"matroska"))
CLUSTER = el(chap.CLUSTER, b"\x00" * 5000)
ATOMS = (atom(0, "Prologue"), atom(95, "Opening"), atom(185, "Part A"), atom(2400, "Ending"), atom(2490, "Preview"))


def write(tmp_path, name, segment_children: bytes) -> str:
    p = tmp_path / name
    p.write_bytes(HEADER + el(chap.SEGMENT, segment_children))
    return str(p)


def test_chapters_before_video(tmp_path):
    path = write(tmp_path, "a.mkv", el(0x1549A966, b"info") + chapters_el(*ATOMS) + CLUSTER)
    chs = chap.chapters(path)
    assert [c.title for c in chs] == ["Prologue", "Opening", "Part A", "Ending", "Preview"]
    seg = chap.segments(chs)
    assert seg["intro"] == {"startMs": 95_000, "endMs": 185_000, "source": "chapters"}
    assert seg["creditsMs"] == 2_400_000


def test_chapters_after_video_via_seekhead(tmp_path):
    info = el(0x1549A966, b"info")
    chapters = chapters_el(*ATOMS)
    # SeekHead position is relative to the segment data start; compute it with a fixed-size SeekHead.
    def seekhead(pos: int) -> bytes:
        return el(chap.SEEKHEAD, el(chap.SEEK, el(chap.SEEK_ID, chap.CHAPTERS_ID_BYTES) + uint(chap.SEEK_POS, pos)))
    probe = seekhead(0)
    pos = len(probe) + len(info) + len(CLUSTER)
    path = write(tmp_path, "b.mkv", seekhead(pos) + info + CLUSTER + chapters)
    assert chap.segments(chap.chapters(path))["intro"]["startMs"] == 95_000


def test_unhelpful_or_broken_files(tmp_path):
    generic = write(tmp_path, "c.mkv", chapters_el(atom(0, "Chapter 01"), atom(600, "Chapter 02")) + CLUSTER)
    assert chap.segments(chap.chapters(generic)) == {"intro": None, "recap": None, "creditsMs": None}
    half = tmp_path / "d.mkv"
    half.write_bytes((HEADER + el(chap.SEGMENT, chapters_el(*ATOMS)))[:40])  # still downloading
    assert chap.chapters(str(half)) == []
    (tmp_path / "e.mp4").write_bytes(b"\x00" * 100)
    assert chap.chapters(str(tmp_path / "e.mp4")) == []
    assert chap.chapters(None) == []


async def test_segments_endpoint_and_series_markers(tmp_path, monkeypatch):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    generic = write(tmp_path, "ep.mkv", chapters_el(atom(0, "Chapter 01")) + CLUSTER)

    async def source(episode_id):
        return streaming.Source(candidates=[generic], size=0, name="ep.mkv"), None, {}
    monkeypatch.setattr(main, "_episode_source", source)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        r = (await c.get("/api/episode/5/segments", params={"tvdb": 77})).json()
        assert r["intro"] is None and r["creditsBeforeEndMs"] is None
        await c.put("/api/markers/series/77", json={"introStartMs": 60_000, "introEndMs": 120_000, "creditsBeforeEndMs": 45_000})
        r = (await c.get("/api/episode/6/segments", params={"tvdb": 77})).json()
        assert r["intro"] == {"startMs": 60_000, "endMs": 120_000, "source": "series"}
        assert r["creditsBeforeEndMs"] == 45_000 and r["creditsSource"] == "series"
        # Another series is unaffected; clearing one value keeps the others.
        assert (await c.get("/api/episode/6/segments", params={"tvdb": 78})).json()["intro"] is None
        await c.put("/api/markers/series/77", json={"creditsBeforeEndMs": None})
        r = (await c.get("/api/episode/6/segments", params={"tvdb": 77})).json()
        assert r["creditsBeforeEndMs"] is None and r["intro"]["endMs"] == 120_000
        assert (await c.put("/api/markers/series/77", json={"introEndMs": "x"})).status_code == 400
        await c.put("/api/markers/series/77", json={"introStartMs": None, "introEndMs": None})
        assert (await c.get("/api/episode/6/segments", params={"tvdb": 77})).json()["intro"] is None


import pytest


@pytest.mark.parametrize("rx,title,want", [
    *[(chap.INTRO, t, True) for t in ["Intro", "Introduction", "Opening", "Opening Credits", "OP", "OP2", "01. Opening",
                                      "Main Titles", "Title Sequence", "Opening Theme", "\u266a Opening", "Abertura", "Intro Start"]],
    *[(chap.INTRO, t, False) for t in ["Opening Night", "Photo Op", "Intro End", "Opening: End", "Prologue", "Chapter 01",
                                       "Cold Open", "Operation"]],
    *[(chap.CREDITS, t, True) for t in ["Credits", "End Credits", "Ending", "ED", "ED1", "Outro", "Closing Credits",
                                        "Final Credits", "Abspann", "Ending Theme", "The Credits", "Cast List"]],
    *[(chap.CREDITS, t, False) for t in ["Happy Ending", "Ed Gein", "Opening Credits", "Credits End", "Endgame", "Edward"]],
    *[(chap.RECAP, t, True) for t in ["Recap", "Previously on", "Previously", "Previously, on Lost", "Last time on",
                                      "Summary", "The Story So Far"]],
    *[(chap.RECAP, t, False) for t in ["The Last Supper", "2023 Recap", "Previous Life", "Lasting"]],
])
def test_chapter_names(rx, title, want):
    assert bool(rx.search(title)) is want


def test_recap_intro_and_first_credits():
    chs = [chap.Chapter(0, None, "Previously on"), chap.Chapter(40_000, None, "Cold open"),
           chap.Chapter(150_000, None, "Opening Credits"), chap.Chapter(210_000, None, "Part 1"),
           chap.Chapter(2_500_000, None, "End Credits"), chap.Chapter(2_560_000, None, "Post-credits scene"),
           chap.Chapter(2_600_000, None, "Credits")]
    seg = chap.segments(chs)
    assert seg["recap"] == {"startMs": 0, "endMs": 40_000, "source": "chapters"}
    assert seg["intro"] == {"startMs": 150_000, "endMs": 210_000, "source": "chapters"}
    assert seg["creditsMs"] == 2_500_000
