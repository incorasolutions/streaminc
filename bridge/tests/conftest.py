import pytest

from app import main


@pytest.fixture(autouse=True)
def _any_quality(monkeypatch):
    """Most tests check the bridge with no download-quality limit; test_quality.py sets the limit itself."""
    monkeypatch.setattr(main.settings, "quality_range", "any")
