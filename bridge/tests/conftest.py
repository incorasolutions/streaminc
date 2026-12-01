import os
import tempfile

import pytest

# the tests' own metadata folder (never the bridge's /config/metadata)
os.environ.setdefault("METADATA_DIR", tempfile.mkdtemp(prefix="streaminc-metadata-"))

from app import discover, main  # noqa: E402


@pytest.fixture(autouse=True)
def _no_saved_tmdb_answers(monkeypatch):
    """Each test talks to its own fake TMDB: answers kept on disk by another test must not answer for it."""
    monkeypatch.setattr(discover.Tmdb, "disk", None)


@pytest.fixture(autouse=True)
def _any_quality(monkeypatch):
    """Most tests check the bridge with no download-quality limit; test_quality.py sets the limit itself."""
    monkeypatch.setattr(main.settings, "quality_range", "any")
