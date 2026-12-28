"""Test isolation: every test uses a temporary data dir, so synthetic fixtures can never reach data/macro.duckdb."""

import pytest

from macro_lab.store import Store


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setenv("MACRO_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MACRO_REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.delenv("MACRO_DB_PATH", raising=False)
    monkeypatch.delenv("BLS_API_KEY", raising=False)
    yield


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "test.duckdb")
    yield s
    s.close()
