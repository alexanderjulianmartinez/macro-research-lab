"""Paths and runtime settings. Everything is local; override locations with environment variables."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Generic client identity: no personal contact details are sent to external services.
USER_AGENT = "macro-research-lab/0.5 (personal economic research; python-httpx)"


def load_dotenv(path: Path | None = None) -> None:
    """Read KEY=VALUE lines from the repository's `.env` (see `.env.example`); real environment variables win."""
    p = path or REPO_ROOT / ".env"
    if not p.is_file():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def data_dir() -> Path:
    return Path(os.environ.get("MACRO_DATA_DIR", REPO_ROOT / "data"))


def db_path() -> Path:
    return Path(os.environ.get("MACRO_DB_PATH", data_dir() / "macro.duckdb"))


def raw_dir() -> Path:
    return data_dir() / "raw"


def reports_dir() -> Path:
    return Path(os.environ.get("MACRO_REPORTS_DIR", REPO_ROOT / "research" / "reports"))


def bls_api_key() -> str | None:
    return os.environ.get("BLS_API_KEY") or None
