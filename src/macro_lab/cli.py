"""`macro` command-line interface."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import typer

from macro_lab.registry import BLS_DISCLAIMER, INDICATORS, KNOWN_GAPS, Source, resolve
from macro_lab.store import Store

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Macro Research Lab: local-first macroeconomic data and research from primary sources.",
)


@app.callback()
def _main() -> None:
    from macro_lab import config

    config.load_dotenv()


def _parse_ts(s: str | None) -> datetime | None:
    return None if s is None else datetime.fromisoformat(s)


@app.command()
def refresh(
    source: list[Source] = typer.Option(None, "--source", "-s", help="Limit to these sources (repeatable)."),
    backfill: bool = typer.Option(
        False, help="Re-request full history (BLS uses ~6 of its 25 daily v1 queries)."
    ),
):
    """Ingest new observations and revisions from the primary sources."""
    from macro_lab.ingest import refresh as run

    with Store() as st:
        failed = False
        for r in run(st, source or None, backfill):
            w = r.result
            typer.echo(
                f"{r.source.value:9} {r.status:9} new={w.new} revised={w.revised} backfill={w.backfill} "
                f"unchanged={w.unchanged}  {r.detail[:160]}"
            )
            failed |= r.status in ("error", "partial")
    raise typer.Exit(1 if failed else 0)


@app.command()
def status():
    """Latest reading, freshness and provenance for every indicator."""
    from macro_lab.snapshot import build_all

    with Store(read_only=True) as st:
        snaps = build_all(st)
        typer.echo(
            f"{'KEY':10} {'PERIOD':11} {'LEVEL':>14} {'KEY CHANGE':>22}  {'FRESHNESS':28} {'SRC':5} FIRST SEEN"
        )
        for i in INDICATORS:
            s, _ = snaps[i.key]
            if not s.available:
                typer.echo(f"{i.key:10} {'—':11} {'no data':>14}")
                continue
            m = s.measures
            key = next(
                (
                    f"{n}={m[n]:+.2f}"
                    for n in ("yoy_pct", "qoq_saar_pct", "avg3m_chg", "chg_12m_pp", "chg_12m_bp")
                    if m.get(n) is not None
                ),
                "",
            )
            typer.echo(
                f"{i.key:10} {s.latest_period:11} {s.value:>14,.3f} {key:>22}  {s.freshness[:28]:28} "
                f"{s.source.upper():5} {s.first_seen_at:%Y-%m-%d} ({s.latest_change_kind})"
                + (f"  missing: {','.join(s.missing_recent)}" if s.missing_recent else "")
            )
        typer.echo("\nLast ingest runs:")
        for _, r in st.runs(8).iterrows():
            typer.echo(
                f"  {r['started_at']:%Y-%m-%d %H:%M} {r['source']:9} {r['status']:9} "
                f"new={r['n_new']} rev={r['n_revised']} {str(r['detail'] or '')[:90]}"
            )
        typer.echo(f"\nNot yet covered: {len(KNOWN_GAPS)} known gaps (see `macro report`).  {BLS_DISCLAIMER}")


@app.command()
def series(
    name: str = typer.Argument(..., help="Indicator key or alias, e.g. CPI, core_pce, nfp, 10y"),
    n: int = typer.Option(15, "--n", help="Rows to show"),
    as_of: str | None = typer.Option(None, help="Show the series as the store knew it at this UTC timestamp"),
    as_json: bool = typer.Option(False, "--json"),
):
    """History and transformations for one indicator."""
    from macro_lab.snapshot import build
    from macro_lab.transforms import measures_for, period_label

    ind = resolve(name)
    with Store(read_only=True) as st:
        snap, t = build(ind, st, as_of=_parse_ts(as_of))
    if t.empty:
        typer.echo(f"No data for {ind.key}. Run `macro refresh`.")
        raise typer.Exit(1)
    if as_json:
        typer.echo(json.dumps(snap.to_dict(), default=str, indent=2))
        return
    typer.echo(f"{ind.name} [{ind.key}] — {ind.units}; {ind.seasonal_adjustment}; {ind.frequency.value}")
    typer.echo(f"Source: {snap.source_name}, series {ind.source_series_id}  ({ind.source_url})")
    typer.echo(
        f"History from {snap.history_start}; {snap.n_periods} observations; {snap.n_revised_periods} periods with "
        f"observed revisions; freshness: {snap.freshness}"
    )
    if snap.percentile_yoy is not None:
        typer.echo(
            f"Latest y/y is at percentile {snap.percentile_yoy:.0f} of its history since {snap.history_start}."
        )
    ms = measures_for(ind)
    view = t.dropna(subset=["value"])
    if ind.frequency.value == "event":
        view = view[view["value"].diff() != 0]  # show decisions, not the daily step series
    view = view.tail(n)
    typer.echo("\n" + f"{'period':12}" + "".join(f"{m.name:>15}" for m in ms))
    for ts, row in view.iterrows():
        typer.echo(
            f"{period_label(ind, ts):12}"
            + "".join(f"{'—':>15}" if row[m.name] != row[m.name] else f"{row[m.name]:>15,.3f}" for m in ms)
        )
    if snap.missing_recent:
        typer.echo(f"\nMissing (not interpolated): {', '.join(snap.missing_recent)}")
    if ind.notes:
        typer.echo(f"\nNote: {ind.notes}")
    if ind.source == Source.BLS:
        typer.echo(BLS_DISCLAIMER)


@app.command()
def revisions(name: str, n: int = typer.Option(20, "--n")):
    """Periods whose values changed after we first observed them."""
    ind = resolve(name)
    with Store(read_only=True) as st:
        df = st.vintages(ind.key)
    if df.empty:
        typer.echo(
            f"No revisions observed yet for {ind.key} (revisions are recorded from the first refresh onward)."
        )
        return
    typer.echo(df[["period", "value", "observed_at", "change_kind"]].tail(n).to_string(index=False))


@app.command()
def report(
    as_of: str | None = typer.Option(None, help="Reproduce using only data observed by this UTC timestamp"),
    save: bool = typer.Option(
        True, help="Write Markdown under research/reports/assessments and record in the store"
    ),
):
    """Generate the reproducible US economic assessment (seven desks) from stored observations."""
    from macro_lab.assessment import assess
    from macro_lab.report import rel, render, write

    with Store(read_only=not save) as st:
        a = assess(st, as_of=_parse_ts(as_of))
        if save:
            path = write(a)
            st.save_assessment(a, rel(path))
            st.record_report(
                a["assessment_id"],
                "assessment",
                rel(path),
                render(a),
                a["data_as_of"],
                a["methodology_version"],
            )
            typer.echo(f"Saved {rel(path)}\n")
    typer.echo("\n".join(f"- {x}" for x in a["summary"]))
    if not save:
        typer.echo("\n" + render(a))


@app.command()
def daily(save: bool = typer.Option(True, help="Store under research/reports/daily (never overwrites)")):
    """Daily briefing: new observations, material changes, upcoming releases, rates, revisions, freshness."""
    from macro_lab import briefing

    with Store(read_only=not save) as st:
        content, meta = briefing.daily(st)
        path = briefing.save(st, "daily", content) if save else None
    typer.echo(content if not save else f"Saved {path} {meta}")


@app.command()
def weekly(save: bool = typer.Option(True, help="Store report, assessment and advisory export")):
    """Weekly conditions report (13 sections), with assessment and export."""
    from macro_lab import briefing, export
    from macro_lab.report import rel
    from macro_lab.report import write as write_assessment

    with Store(read_only=not save) as st:
        content, extra = briefing.weekly(st)
        if not save:
            typer.echo(content)
            return
        typer.echo(f"Saved {briefing.save(st, 'weekly', content)}")
        a = extra["assessment"]
        path = write_assessment(a)
        st.save_assessment(a, rel(path))
        typer.echo(f"Saved {rel(path)}")
        typer.echo(f"Saved {export.write(st, a, extra['tensions'], extra['hypotheses'])}")


@app.command()
def tensions(save: bool = typer.Option(False, help="Store under research/reports/tensions")):
    """Research tensions A-D: evidence, consistent explanations, untestable parts, status."""
    from macro_lab import briefing
    from macro_lab import tensions as T
    from macro_lab.assessment import context

    with Store(read_only=not save) as st:
        body = "\n".join(["# Research tensions A-D", "", *T.render(T.investigate(context(st)))])
        typer.echo(f"Saved {briefing.save(st, 'tensions', body)}" if save else body)


@app.command()
def hypotheses(
    record: bool = typer.Option(False, help="Append an evaluation row if status/evidence changed"),
):
    """Status of tracked hypotheses (definitions are frozen; evaluations are append-only)."""
    from macro_lab import hypotheses as H

    with Store(read_only=not record) as st:
        rows = H.evaluate_and_record(st) if record else H.evaluate(st)
        hist = st.hypothesis_evaluations(limit=20)
    for h in H.HYPOTHESES:
        typer.echo(
            f"{h.hypothesis_id} [{h.created_at}, horizon {h.horizon}, sha256 {h.sha256[:12]}] {h.title}\n"
            f"   Statement: {h.statement}\n   Invalidation: {h.invalidation}"
        )
    typer.echo("\n" + "\n".join(H.render(rows)))
    typer.echo(f"\n{len(hist)} recorded evaluations (latest first).")


@app.command("calendar")
def calendar_cmd(
    days: int = typer.Option(14, help="Days ahead"),
    refresh_feeds: bool = typer.Option(False, "--refresh", help="Re-read official calendars first"),
    past: int = typer.Option(0, help="Also show releases from this many days back with status"),
):
    """Official release calendar: scheduled (ET), reference period, status, first observation."""
    from datetime import timedelta

    from macro_lab import release_calendar as cal
    from macro_lab.store import utcnow

    with Store(read_only=not refresh_feeds) as st:
        if refresh_feeds:
            for line in cal.refresh_calendar(st):
                typer.echo(line)
        now = utcnow()
        df = cal.releases(st, now - timedelta(days=past), now + timedelta(days=days), now)
    if df.empty:
        typer.echo("No releases stored. Run `macro calendar --refresh`.")
        return
    for _, r in df.iterrows():
        ref = r["reference_period"] if isinstance(r["reference_period"], str) else "—"
        seen = (
            f" first observed {r['first_observed_at']:%Y-%m-%d %H:%M}Z"
            if r["first_observed_at"] == r["first_observed_at"] and r["first_observed_at"] is not None
            else ""
        )
        typer.echo(
            f"{r['scheduled_local_et']:22} {r['status']:9} {ref:8} {r['source_agency'][:12]:12} {r['release_name'][:90]}{seen}"
        )
    typer.echo(
        "\nScheduled times are agency plans; publication times are never inferred (see docs/release-calendar.md)."
    )


@app.command()
def export(out: str | None = typer.Option(None, help="Directory (default exports/capital-lab)")):
    """Write the advisory JSON export (schema v3, docs/exports.md) from a fresh assessment."""
    from macro_lab import export as E
    from macro_lab import hypotheses as H
    from macro_lab import tensions as T
    from macro_lab.assessment import assess, context

    with Store() as st:
        c = context(st)
        a = assess(st, ctx=c)
        typer.echo(f"Saved {E.write(st, a, T.investigate(c), H.evaluate(st), Path(out) if out else None)}")


@app.command()
def study(
    which: str = typer.Argument(
        "all", help="A | A-pit | B | B2 | C | C2 | D | revisions | uncertainty | signal-validation | all"
    ),
    save: bool = typer.Option(True, help="Persist to research/studies and research_results"),
):
    """Run reproducible historical studies (descriptive; see docs/research-framework.md)."""
    from macro_lab.research import framework, studies

    names = list(studies.ALL) if which == "all" else [which]
    if unknown := [n for n in names if n not in studies.ALL]:
        raise typer.BadParameter(f"unknown study {unknown[0]!r}; choose from {', '.join(studies.ALL)} or all")
    failed = []
    with Store(read_only=not save) as st:
        for n in names:
            try:
                r = studies.ALL[n](st)
            except Exception as e:  # usually missing inputs on a partly loaded store; other studies still run
                failed.append(n)
                typer.echo(
                    f"Study {n}: could not run ({type(e).__name__}: {e}). Its inputs may not be loaded yet; "
                    "see `macro status` and `macro vintages`.",
                    err=True,
                )
                continue
            if save:
                typer.echo(f"Saved {framework.persist(st, r)}")
            else:
                typer.echo(framework.render(r, str(st.data_as_of())))
    raise typer.Exit(1 if failed else 0)


@app.command()
def vintages(
    key: str | None = typer.Argument(
        None, help="Series key to show first/second/third/latest (e.g. GDP_GROWTH_SAAR_PUBLISHED)"
    ),
    load: bool = typer.Option(False, help="Crawl the BEA archive and append new release vintages"),
    since_year: int = typer.Option(2003, help="First reference year to load"),
    include_hist: bool = typer.Option(False, help="Also parse the 2010-2017 *_Hist workbooks"),
    n: int = typer.Option(12, "--n"),
):
    """BEA archive release vintages (true historical releases; separate from latest-vintage history)."""
    from macro_lab import vintages as V

    if load:
        typer.echo(V.cli_load(since_year=since_year, include_hist=include_hist))
        return
    with Store(read_only=True) as st:
        if key is None:
            typer.echo(V.summary(st).to_string(index=False))
        else:
            t = V.release_table(st, key.upper())
            typer.echo(t.tail(n).to_string(index=False) if not t.empty else f"No vintages stored for {key}.")


@app.command()
def signals(save: bool = typer.Option(True, help="Record new signal states and forward evaluations")):
    """Signal states (descriptive and experimental; none validated as predictive)."""
    from macro_lab import signals as S

    with Store(read_only=not save) as st:
        rs = S.evaluate_all(st)
        typer.echo(S.render(rs, st.data_as_of()))
        if save:
            typer.echo(f"recorded {S.record(st, rs)} new rows; forward evaluations {S.evaluate_forward(st)}")


@app.command()
def scenarios():
    """Scenario assessment: conditions vs current evidence (counts, not probabilities)."""
    from macro_lab import scenarios as SC

    with Store(read_only=True) as st:
        typer.echo(SC.render(SC.assess(st), st.data_as_of()))


@app.command("cross-asset")
def cross_asset():
    """Cross-asset transmission report (mechanisms and channel state; no prices or forecasts)."""
    from macro_lab import cross_asset as X

    with Store(read_only=True) as st:
        typer.echo(X.render(st, st.data_as_of()))


@app.command()
def uncertainty():
    """Latest observations with empirical historical revision ranges (not confidence intervals)."""
    from macro_lab import uncertainty as U

    with Store(read_only=True) as st:
        typer.echo("\n".join(U.render_current(st)))


@app.command()
def sensitivities():
    """Cross-asset sensitivity arithmetic on current rates and labelled hypothetical inputs (not forecasts)."""
    from macro_lab import sensitivities as SE

    with Store(read_only=True) as st:
        typer.echo(SE.render(st, st.data_as_of()))


@app.command()
def shocks():
    """Scenario shocks: assumptions, mechanisms, sensitivities and observable conditions (counts only)."""
    from macro_lab import shocks as SH

    with Store(read_only=True) as st:
        typer.echo(SH.render(SH.assess(st), st.data_as_of()))


@app.command("global")
def global_report():
    """Comparative US/euro area/UK/Japan/Canada/China table with comparability notes (no ranking, no score)."""
    from macro_lab import global_view as G

    with Store(read_only=True) as st:
        typer.echo(G.render(st, st.data_as_of()))


@app.command("financial-conditions")
def financial_conditions():
    """US financial conditions by dimension: costs, availability, borrower quality, stress (no composite score)."""
    from macro_lab import financial_conditions as FC

    with Store(read_only=True) as st:
        typer.echo(FC.render(st, st.data_as_of()))


@app.command("import-bls-calendar")
def import_bls_calendar(path: str):
    """Validate a manually downloaded BLS ICS calendar and place it at data/calendars/bls.ics."""
    from macro_lab import manual_imports as M

    typer.echo(M.import_bls_calendar(path))


@app.command("import-vintages")
def import_vintages(
    path: str,
    kind: str = typer.Option("ces", help="ces (CES vintage workbook) | csv (long CSV)"),
    label: str = typer.Option("manual", help="Label for long-CSV imports"),
):
    """Append manually downloaded historical releases to release_vintages (append-only; conflicts refused)."""
    from macro_lab import manual_imports as M

    with Store() as st:
        typer.echo(M.import_ces_vintages(st, path) if kind == "ces" else M.import_long_csv(st, path, label))


@app.command()
def research(save: bool = typer.Option(True)):
    """Save the signals, scenario and cross-asset reports (timestamped; never overwritten)."""
    from macro_lab import research_reports

    with Store() as st:
        for x in research_reports.save_weekly(st):
            typer.echo(f"Saved {x}")


@app.command()
def indicators(markdown: bool = typer.Option(False, help="Emit the docs/indicators.md catalogue")):
    """Indicator catalogue: meaning, source, units, frequency, SA, transforms, cadence, coverage, limits."""
    from macro_lab.catalog import catalogue, table

    with Store(read_only=True) as st:
        typer.echo(catalogue(st) if markdown else table(st))


@app.command()
def jobs(n: int = typer.Option(10, "--n")):
    """Recent scheduled job runs and their outcomes."""
    with Store(read_only=True) as st:
        df = st.jobs(n)
    for _, r in df.iterrows():
        typer.echo(
            f"{r['started_at']:%Y-%m-%d %H:%M}Z {r['job']:10} {r['status']:8} {str(r['detail'] or '').splitlines()[:1]}"
        )


@app.command("run-scheduled")
def run_scheduled(
    force_reports: bool = typer.Option(False, help="Write daily+weekly reports regardless of time"),
    dry_run: bool = typer.Option(False, help="Show decisions without fetching"),
):
    """Entry point for launchd: source-aware refresh, hypotheses, reports, export. Records job_runs."""
    from macro_lab.scheduler import run

    status, lines = run(force_reports=force_reports, dry_run=dry_run)
    typer.echo("\n".join(lines))
    raise typer.Exit(0 if status in ("ok", "skipped") else 1)


@app.command()
def schedule(action: str = typer.Argument("status", help="install | uninstall | status")):
    """Manage this repository's own launchd agent (macOS; label from MACRO_LAUNCHD_LABEL)."""
    from macro_lab import launchd

    typer.echo(launchd.manage(action))


@app.command()
def web(port: int = typer.Option(8501)):
    """Launch the local dashboard (Streamlit)."""
    app_path = Path(__file__).parent / "dashboard" / "app.py"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(app_path),
            "--server.port",
            str(port),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        check=False,
    )


if __name__ == "__main__":
    app()
