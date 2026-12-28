"""Render assessment payloads as persistent Markdown and write reports without ever overwriting earlier ones."""

from __future__ import annotations

from pathlib import Path

from macro_lab import config

DISCLAIMER = (
    "Descriptive research only. Not an investment recommendation; no position, allocation or trade is "
    "implied. Mechanisms and asset implications are hypotheses for research."
)


def bullets(items: list[str], empty: str = "None identified by the current rules.") -> str:
    return "\n".join(f"- {x}" for x in items) if items else f"- _{empty}_"


def _num(v) -> str:
    if v is None:
        return "n/a"
    return f"{v:,.2f}" if abs(v) < 1e5 else f"{v:,.0f}"


def write_unique(directory: Path, stem: str, content: str, suffix: str = ".md") -> Path:
    """Write `content` to directory/stem.md; never overwrite: append -2, -3 ... if the name is taken."""
    directory.mkdir(parents=True, exist_ok=True)
    p, n = directory / f"{stem}{suffix}", 2
    while p.exists():
        p, n = directory / f"{stem}-{n}{suffix}", n + 1
    with open(p, "x") as f:  # 'x' fails rather than overwrite, even in a race
        f.write(content)
    return p


def rel(path: Path) -> str:
    return str(path.relative_to(config.REPO_ROOT)) if path.is_relative_to(config.REPO_ROOT) else str(path)


def evidence_table(evidence: list[dict]) -> list[str]:
    out = [
        "| Indicator | Measure | Value | Period | Source | First seen by us |",
        "|---|---|---|---|---|---|",
    ]
    for e in evidence:
        kind = " (backfill)" if e["change_kind"] == "backfill" else ""
        out.append(
            f"| {e['indicator']} | {e['label']} | {e['display']} | {e['period']} | {e['source'].upper()} | "
            f"{(e['first_seen_at'] or '')[:16]}{kind} |"
        )
    return out


def render_section(s: dict, level: str = "##") -> list[str]:
    out = [f"{level} {s['title']}  ·  _{s['desk']}_", ""]
    if s["unsupported"]:
        return out + ["**Withheld (missing data):**", bullets(s["unsupported"]), ""]
    out += [
        f"**Condition:** {s['condition']}",
        "",
        f"**Confidence:** {s['confidence']} ({s['confidence_reason']})",
        "",
        "**Latest observations and recent changes**",
        bullets(s["latest"]),
        "",
        "**Historical context**",
        bullets(s["context"]),
        "",
        *evidence_table(s["evidence"]),
        "",
        "**Supporting evidence**",
        bullets(s["supporting"]),
        "",
        "**Contradictory evidence**",
        bullets(s["contradictory"]),
        "",
        f"**Interpretation:** {s['interpretation']}",
        "",
        "**Limitations**",
        bullets(s["limitations"]),
        "",
        "**Research questions**",
        bullets(s["research_questions"]),
        "",
        "**Potentially affected asset classes (hypotheses)**",
        bullets(s["assets"]),
        "",
    ]
    return out


def provenance(a: dict) -> list[str]:
    dq = a["data_quality"]
    out = [
        "## Data quality and provenance",
        "",
        f"- Point-in-time status: {dq['point_in_time_note']}",
        f"- Latest values that were forward-observed: {dq['latest_values_forward_observed']} of {dq['latest_values_total']}.",
        f"- Not current: {', '.join(dq['not_current']) or 'none'}.",
        f"- Unavailable: {', '.join(dq['unavailable']) or 'none'}.",
    ]
    out += [
        f"- {k}: no observation for {', '.join(v)} (left missing; not interpolated)."
        for k, v in dq["missing_recent_periods"].items()
    ]
    out += [
        "",
        "| Key | Latest period | Level | Units | Source series | Source file published | First seen | Freshness |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for k, sn in a["snapshots"].items():
        out.append(
            f"| {k} | {sn['latest_period'] or 'n/a'} | {_num(sn['value'])} | {sn['units']} | "
            f"{sn['source'].upper()} `{sn['source_series_id']}` | {(sn['source_published_at'] or 'unknown')[:10]} | "
            f"{(sn['first_seen_at'] or '')[:10]} | {sn['freshness']} |"
        )
    out += ["", "## Known coverage gaps", "", bullets(a["known_gaps"]), "", "## Sources and attribution", ""]
    out += [f"- {v}" for v in a["sources"].values()] + [""] + [f"- {x}" for x in a["attribution"]] + [""]
    return out


def render(a: dict) -> str:
    out = [
        f"# US economic assessment — {a['data_as_of'][:10]}",
        "",
        f"> **Question:** {a['question']}",
        ">",
        f"> Assessment `{a['assessment_id']}` · methodology `{a['methodology_version']}` · data as of "
        f"{a['data_as_of']} UTC · created {a['created_at']} UTC · inputs sha256 `{a['inputs_sha256'][:16]}…`",
        ">",
        f"> {DISCLAIMER}",
        "",
        "## Summary by desk (no composite score)",
        "",
        bullets(a["summary"]),
        "",
    ]
    for s in a["sections"]:
        out += render_section(s)
    return "\n".join(out + provenance(a))


def write(a: dict, directory: Path | None = None) -> Path:
    d = (directory or config.reports_dir()) / "assessments"
    return write_unique(
        d, f"{a['created_at'][:16].replace(':', '').replace(' ', 'T')}Z-us-assessment", render(a)
    )
