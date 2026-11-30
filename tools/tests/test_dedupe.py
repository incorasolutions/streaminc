import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dedupe_hardlinks as d  # noqa: E402

MB = 1024 * 1024


def write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def setup(tmp_path):
    big = os.urandom(3 * MB)
    dl = tmp_path / "downloads"
    lib = tmp_path / "movies"
    a_dl = write(dl / "Dune.2021.1080p.WEB" / "Dune.2021.1080p.WEB.mkv", big)
    a_lib = write(lib / "Dune (2021)" / "Dune (2021) WEBDL-1080p.mkv", big)                  # duplicate
    up = os.urandom(3 * MB)
    b_dl = write(dl / "Up.2009.1080p" / "Up.2009.1080p.mkv", up)
    up_other = bytearray(up)
    up_other[-10] ^= 0xFF  # same size and same start/middle, differs only near the end
    b_lib = write(lib / "Up (2009)" / "Up (2009) Bluray-1080p.mkv", bytes(up_other))
    c_lib = write(lib / "Home Video (2020)" / "home.mkv", os.urandom(2 * MB))                 # unique
    srt = write(lib / "Dune (2021)" / "Dune (2021).ro.srt", b"1\n00:00:01,000 --> 00:00:02,000\nx\n")
    poster = write(lib / "Dune (2021)" / "poster.jpg", b"jpg")
    return dl, lib, a_dl, a_lib, b_dl, b_lib, c_lib, srt, poster


def test_dry_run_changes_nothing(tmp_path, capsys):
    dl, lib, a_dl, a_lib, *_ = setup(tmp_path)
    before = os.stat(a_lib).st_ino
    assert d.main(["--downloads", str(dl), "--library", str(lib), "--min-size-mb", "1"]) == 0
    assert os.stat(a_lib).st_ino == before
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "Can be linked: 1 files" in out


def test_apply_links_only_identical_and_never_deletes(tmp_path, capsys):
    dl, lib, a_dl, a_lib, b_dl, b_lib, c_lib, srt, poster = setup(tmp_path)
    content = a_lib.read_bytes()
    log = tmp_path / "log.csv"
    assert d.main(["--downloads", str(dl), "--library", str(lib), "--min-size-mb", "1",
                   "--apply", "--log", str(log)]) == 0
    assert os.stat(a_lib).st_ino == os.stat(a_dl).st_ino          # now one file on disk
    assert a_lib.read_bytes() == content and a_dl.exists()
    assert os.stat(b_lib).st_ino != os.stat(b_dl).st_ino          # different content: untouched
    for p in (b_lib, c_lib, srt, poster, b_dl):
        assert p.exists()
    assert not list(lib.rglob("*.streaminc-link"))
    out = capsys.readouterr().out
    assert "Linked: 1 files" in out and "DIFFERENT file/release" in out
    assert "Dune (2021) WEBDL-1080p.mkv" in log.read_text()
    # second run: nothing left to do
    assert d.main(["--downloads", str(dl), "--library", str(lib), "--min-size-mb", "1", "--apply",
                   "--log", str(log)]) == 0
    assert "Already hardlinked (nothing to do): 1" in capsys.readouterr().out


def test_same_title_matching():
    assert d.same_title("/dl/Show.S01E02.1080p.mkv", "/tv/Show/Season 1/Show - S01E02 - Pilot.mkv")
    assert not d.same_title("/dl/Show.S01E03.1080p.mkv", "/tv/Show/Season 1/Show - S01E02.mkv")


def test_cross_device_is_detected_up_front(tmp_path, capsys, monkeypatch):
    import errno
    dl, lib, a_dl, a_lib, *_ = setup(tmp_path)
    real_link = os.link

    def fake_link(src, dst):
        if str(lib) in str(dst):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_link(src, dst)

    monkeypatch.setattr(d.os, "link", fake_link)
    inode = os.stat(a_lib).st_ino
    assert d.main(["--downloads", str(dl), "--library", str(lib), "--min-size-mb", "1", "--apply",
                   "--log", str(tmp_path / "l.csv")]) == 0
    out = capsys.readouterr().out
    assert "separate mount points" in out and "CAN'T be linked yet" in out and "LINK " not in out
    assert os.stat(a_lib).st_ino == inode and not list(dl.rglob(".streaminc-probe*"))
