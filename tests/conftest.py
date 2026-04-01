import pytest


@pytest.fixture(autouse=True)
def lexis_home(tmp_path, monkeypatch):
    """Keep run folders out of the working directory."""
    monkeypatch.setenv("LEXIS_HOME", str(tmp_path / "home"))
