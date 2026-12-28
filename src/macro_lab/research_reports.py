"""Timestamped signals, scenario, shock, sensitivity, uncertainty, cross-asset, financial-conditions and global reports (saved under research/reports/<kind>/, never overwritten)."""

from __future__ import annotations

from macro_lab import cross_asset, scenarios, sensitivities, shocks, signals, uncertainty
from macro_lab.briefing import save
from macro_lab.report import DISCLAIMER


def save_weekly(store) -> list[str]:
    as_of = store.data_as_of()
    out = []
    rs = signals.evaluate_all(store)
    signals.record(store, rs)
    signals.evaluate_forward(store)
    for kind, body in (
        ("signals", signals.render(rs, as_of)),
        ("scenarios", scenarios.render(scenarios.assess(store), as_of)),
        ("cross-asset", cross_asset.render(store, as_of)),
        ("shocks", shocks.render(shocks.assess(store), as_of)),
        ("sensitivities", sensitivities.render(store, as_of)),
        (
            "uncertainty",
            f"# Observation uncertainty — {as_of}\n\n" + "\n".join(uncertainty.render_current(store)),
        ),
        *_optional(store, as_of),
    ):
        out.append(save(store, kind, body + f"\n---\n{DISCLAIMER}\n"))
    return out


def _optional(store, as_of) -> list[tuple[str, str]]:
    """Reports from modules that depend on optional sources (financial conditions, global comparison)."""
    out = []
    for mod, kind in (
        ("macro_lab.financial_conditions", "financial-conditions"),
        ("macro_lab.global_view", "global"),
    ):
        try:
            m = __import__(mod, fromlist=["render"])
        except ImportError:
            continue
        out.append((kind, m.render(store, as_of)))
    return out
