"""Live acceptance checks against the real primary sources. Run explicitly: `uv run pytest -m live`.

Uses a temporary store. BLS fetch spends ~6 of the 25 daily unregistered API queries.
"""

import pytest

from macro_lab.ingest import refresh
from macro_lab.registry import INDICATORS
from macro_lab.snapshot import build_all

pytestmark = pytest.mark.live


def test_all_sources_ingest_real_data(store):
    results = refresh(store)
    assert all(r.status == "ok" for r in results), [(r.source, r.detail) for r in results]
    snaps = build_all(store)
    for ind in INDICATORS:
        s, _ = snaps[ind.key]
        assert s.available and s.value is not None, ind.key
        assert s.freshness in ("current", "event-driven"), (ind.key, s.freshness)
    # Second refresh observes no spurious revisions.
    again = refresh(store)
    assert sum(r.result.revised for r in again) == 0
