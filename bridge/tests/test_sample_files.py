import os

from app import streaming


def _f(d, name, size):
    p = d / name
    with open(p, "wb") as fh:
        fh.truncate(size)
    return str(p)


def test_movie_sample_uses_real_file(tmp_path):
    sample = _f(tmp_path, "Wanted (2008) 720p DTS-sample.mkv", 71_000)
    real = _f(tmp_path, "Wanted (2008) 720p DTS.mkv", 7_000_000)
    _f(tmp_path, "Wanted (2008) 720p DTS.ron.srt", 50)
    assert streaming.real_file(sample, movie=True) == real
    src = streaming.library_source(sample, 71_000)
    assert src.candidates == [real] and src.size == 7_000_000 and src.name == "Wanted (2008) 720p DTS.mkv"


def test_movie_sample_in_sample_folder(tmp_path):
    (tmp_path / "Sample").mkdir()
    sample = _f(tmp_path / "Sample", "wanted.2008.720p-grp-sample.mkv", 1000)
    real = _f(tmp_path, "wanted.2008.720p-grp.mkv", 900_000)
    assert streaming.real_file(sample, movie=True) == real


def test_episode_sample_only_same_name(tmp_path):
    sample = _f(tmp_path, "Show S01E02 sample.mkv", 1000)
    _f(tmp_path, "Show S01E01.mkv", 900_000)      # another episode: never picked
    assert streaming.real_file(sample, movie=False) == sample
    real = _f(tmp_path, "Show S01E02.mkv", 800_000)
    assert streaming.real_file(sample, movie=False) == real


def test_normal_file_untouched(tmp_path):
    f = _f(tmp_path, "Movie (2020).mkv", 1000)
    _f(tmp_path, "Movie (2020) extended.mkv", 9_000_000)
    assert streaming.real_file(f, movie=True) == f
    assert not os.path.exists(str(tmp_path / "nothing"))
