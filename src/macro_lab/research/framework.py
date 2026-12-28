"""Lightweight framework for reproducible economic studies (not a general quant platform).

A study declares its question, observation window, the vintage mode of its data and its methodology version,
then produces a `StudyResult`: findings with evidence references, tables, sample sizes, sensitivity checks and
limitations. Results are written as Markdown under research/studies/ (never overwritten) and recorded in the
`research_results` table with the inputs fingerprint, so any study can be rerun and compared.

Vintage modes:
- `latest`: today's revised data (descriptive history; NOT what was known at the time).
- `real_time`: values as first published (from `release_vintages`); genuine point-in-time research.
- `mixed`: both, compared explicitly (e.g. revision studies).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

import pandas as pd

from macro_lab import config
from macro_lab.report import rel, write_unique
from macro_lab.store import Store, utcnow

FRAMEWORK_VERSION = "research-framework-v1"
VintageMode = Literal["latest", "real_time", "mixed"]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS research_results (
    result_id VARCHAR PRIMARY KEY,
    study_id VARCHAR NOT NULL,
    title VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL,
    data_as_of TIMESTAMP,
    vintage_mode VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    inputs_sha256 VARCHAR NOT NULL,
    path VARCHAR NOT NULL,
    payload JSON NOT NULL
);
"""


@dataclass(frozen=True)
class Study:
    study_id: str
    title: str
    question: str
    window: tuple[str, str]
    vintage_mode: VintageMode
    methodology_version: str
    indicators: tuple[str, ...]
    analysis_kind: Literal["descriptive", "point_in_time", "partial_point_in_time"] = "descriptive"


@dataclass
class Finding:
    text: str
    evidence: list[str] = field(default_factory=list)  # references to tables/series, e.g. "table:episodes"
    kind: Literal["descriptive", "statistical", "limitation"] = "descriptive"


@dataclass
class StudyResult:
    study: Study
    summary: str
    findings: list[Finding] = field(default_factory=list)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    table_notes: dict[str, str] = field(default_factory=dict)
    sample: dict[str, object] = field(default_factory=dict)
    sensitivity: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    inputs_sha256: str = ""

    def to_payload(self) -> dict:
        return {
            "study": asdict(self.study),
            "summary": self.summary,
            "findings": [asdict(f) for f in self.findings],
            "tables": {
                k: json.loads(v.to_json(orient="split", date_format="iso", default_handler=str))
                for k, v in self.tables.items()
            },
            "sample": self.sample,
            "sensitivity": self.sensitivity,
            "limitations": self.limitations,
            "next_steps": self.next_steps,
            "inputs_sha256": self.inputs_sha256,
            "framework_version": FRAMEWORK_VERSION,
        }


def ensure_schema(store: Store) -> None:
    if not getattr(store, "read_only", False):
        store.con.execute(SCHEMA_SQL)


def inputs_fingerprint(store: Store, keys: tuple[str, ...], extra: str = "") -> str:
    h = hashlib.sha256(extra.encode())
    for k in sorted(keys):
        df = store.series(k)
        h.update(k.encode())
        h.update(df[["period", "value"]].to_csv(index=False).encode())
    return h.hexdigest()


def _md_table(df: pd.DataFrame, max_rows: int = 60) -> str:
    view = df.head(max_rows).copy()
    for c in view.columns:
        if pd.api.types.is_float_dtype(view[c]):
            view[c] = view[c].map(lambda x: "" if pd.isna(x) else f"{x:,.2f}")
    view = view.map(lambda x: "" if x is None or (not isinstance(x, str) and pd.isna(x)) else str(x))
    view = view.replace({"nan": "", "NaT": "", "None": ""})
    cols = [str(c) for c in view.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(r) + " |" for r in view.itertuples(index=False, name=None)]
    if len(df) > max_rows:
        out.append(f"\n_{len(df) - max_rows} more rows in the JSON payload._")
    return "\n".join(out)


def render(r: StudyResult, data_as_of: str | None) -> str:
    s = r.study
    kind = {
        "point_in_time": "**Point-in-time study** (data as originally published).",
        "partial_point_in_time": "**Partially point-in-time study**: some inputs are as originally published, others "
        "are latest-vintage (revised) data; the study states which.",
    }.get(
        s.analysis_kind,
        "**Descriptive historical analysis** on latest-vintage (revised) data: it shows what happened by "
        "today's measurement, not what was known at the time.",
    )
    out = [
        f"# {s.title}",
        "",
        f"> **Question:** {s.question}",
        ">",
        f"> Study `{s.study_id}` · methodology `{s.methodology_version}` · framework `{FRAMEWORK_VERSION}` · "
        f"window {s.window[0]} to {s.window[1]} · vintage mode `{s.vintage_mode}` · data as of {data_as_of} UTC · "
        f"inputs sha256 `{r.inputs_sha256[:16]}…`",
        ">",
        f"> {kind} Historical relationships described here are not evidence of predictive power.",
        "",
        "## Summary",
        "",
        r.summary,
        "",
        "## Findings",
        "",
    ]
    out += [
        f"{i}. {f.text}" + (f" _(evidence: {', '.join(f.evidence)})_" if f.evidence else "")
        for i, f in enumerate(r.findings, 1)
    ]
    out += ["", "## Sample", ""] + [f"- {k}: {v}" for k, v in r.sample.items()]
    for name, df in r.tables.items():
        out += ["", f"## Table: {name}", ""]
        if name in r.table_notes:
            out += [r.table_notes[name], ""]
        out += [_md_table(df)]
    if r.sensitivity:
        out += ["", "## Sensitivity", ""] + [f"- {x}" for x in r.sensitivity]
    out += ["", "## Limitations", ""] + [f"- {x}" for x in r.limitations]
    if r.next_steps:
        out += ["", "## Next steps", ""] + [f"- {x}" for x in r.next_steps]
    out += ["", f"Indicators: {', '.join(s.indicators)}. Sources and terms: docs/data-sources.md.", ""]
    return "\n".join(out)


def studies_dir():
    return config.REPO_ROOT / "research" / "studies"


def persist(store: Store, r: StudyResult) -> str:
    ensure_schema(store)
    now = utcnow()
    as_of = store.data_as_of()
    md = render(r, str(as_of))
    path = write_unique(studies_dir(), f"{now:%Y-%m-%d}-{r.study.study_id}", md)
    payload = r.to_payload()
    write_unique(
        studies_dir() / "data",
        f"{now:%Y-%m-%dT%H%MZ}-{r.study.study_id}",
        json.dumps(payload, indent=1, default=str),
        ".json",
    )
    store.con.execute(
        "INSERT INTO research_results VALUES (?,?,?,?,?,?,?,?,?,?)",
        [
            Path(path).stem,  # unique: write_unique never reuses a file name
            r.study.study_id,
            r.study.title,
            now,
            as_of,
            r.study.vintage_mode,
            r.study.methodology_version,
            r.inputs_sha256,
            rel(path),
            json.dumps(payload, default=str),
        ],
    )
    store.record_report(
        f"study-{Path(path).stem}",
        "study",
        rel(path),
        md,
        as_of,
        r.study.methodology_version,
    )
    return rel(path)


def today() -> date:
    return date.today()
