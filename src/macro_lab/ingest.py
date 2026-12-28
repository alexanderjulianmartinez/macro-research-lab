"""Refresh orchestration: run each source independently so one failure never blocks the others."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass

from macro_lab.registry import Source
from macro_lab.sources import (
    FetchResult,
    bea,
    bis,
    bls,
    board_dfa,
    board_h8,
    board_housedebt,
    board_release,
    board_z1,
    boc,
    boj,
    census,
    dol,
    ecb,
    esri,
    estat,
    eurostat,
    fed,
    fed_ddp,
    freddie,
    gz_spread,
    mof_japan,
    nyfed,
    oecd,
    ofr,
    statcan,
    term_premium,
    treasury,
)
from macro_lab.store import Store, WriteResult

FETCHERS: dict[Source, Callable[[Store, bool], FetchResult]] = {
    Source.BLS: bls.fetch,
    Source.BEA: bea.fetch,
    Source.TREASURY: treasury.fetch,
    Source.FED: fed.fetch,
    Source.FED_DDP: fed_ddp.fetch,  # legacy; no indicators registered (kept until 2027-07-01)
    Source.FED_BOARD: board_release.fetch,
    Source.ECB: ecb.fetch,
    Source.FED_Z1: board_z1.fetch,
    Source.FED_DSR: board_housedebt.fetch,
    Source.FED_DFA: board_dfa.fetch,
    Source.FED_BOARD_H8: board_h8.fetch,
    Source.FED_BOARD_EBP: gz_spread.fetch,
    Source.FED_BOARD_KW: term_premium.fetch_kw,
    Source.NYFED_ACM: term_premium.fetch_acm,
    Source.OFR: ofr.fetch,
    Source.BOC: boc.fetch,
    Source.STATCAN: statcan.fetch,
    Source.BOJ: boj.fetch,
    Source.MOF_JAPAN: mof_japan.fetch,
    Source.ESTAT: estat.fetch,
    Source.ESRI: esri.fetch,
    Source.EUROSTAT: eurostat.fetch,
    Source.BIS: bis.fetch,
    Source.OECD: oecd.fetch,
    Source.NYFED: nyfed.fetch,
    Source.DOL: dol.fetch,
    Source.CENSUS: census.fetch,
    Source.FREDDIE: freddie.fetch,
}


@dataclass
class RunSummary:
    source: Source
    status: str
    result: WriteResult
    detail: str


# Sources whose terms restrict scripted retrieval: fetched only when the user opts in (see DATA_SOURCES.md).
OPT_IN: dict[Source, tuple[str, str]] = {
    Source.FREDDIE: (
        "MACRO_ENABLE_FREDDIE_PMMS",
        "Freddie Mac's site terms (updated 2026-09-11) restrict automated retrieval and caching without written "
        "authorization",
    ),
}


def opted_out(source: Source) -> str | None:
    """Reason a source is disabled by default, or None if it may be fetched."""
    if source not in OPT_IN:
        return None
    var, why = OPT_IN[source]
    if os.environ.get(var, "").strip().lower() in ("1", "true", "yes"):
        return None
    return f"disabled by default: {why}. Set {var}=1 after reviewing the terms to fetch it."


def refresh_source(store: Store, source: Source, backfill: bool = False) -> RunSummary:
    if reason := opted_out(source):
        return RunSummary(source, "skipped", WriteResult(), reason)
    run_id, started = store.start_run(source.value)
    try:
        fr = FETCHERS[source](store, backfill)
    except Exception as e:  # recorded, reported, and the next source still runs
        detail = f"{type(e).__name__}: {e}"
        store.finish_run(run_id, "error", detail=detail)
        return RunSummary(source, "error", WriteResult(), detail)
    detail = " | ".join(fr.notes)
    if fr.not_modified:
        store.finish_run(run_id, "unchanged", detail=detail, raw_paths=fr.raw_paths)
        return RunSummary(source, "unchanged", WriteResult(), detail)
    wr = store.write_observations(fr.observations, run_id, started, fr.source_published_at)
    status = "partial" if fr.errors else "ok"
    if fr.errors:
        detail = f"{detail} | FAILED: {'; '.join(fr.errors)}"
    store.finish_run(run_id, status, wr, detail, fr.raw_paths, fr.source_published_at)
    return RunSummary(source, status, wr, detail)


def refresh(store: Store, sources: list[Source] | None = None, backfill: bool = False) -> list[RunSummary]:
    return [refresh_source(store, s, backfill) for s in (sources or list(Source))]
