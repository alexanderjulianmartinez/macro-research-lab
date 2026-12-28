"""Local dashboard: `macro web`. Reads the store read-only; never fetches or writes data."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from macro_lab import config
from macro_lab import hypotheses as H
from macro_lab import release_calendar as cal
from macro_lab import tensions as T
from macro_lab.assessment import assess, context
from macro_lab.registry import BY_KEY, INDICATORS, KNOWN_GAPS, SOURCE_NAMES, Frequency
from macro_lab.report import render_section
from macro_lab.store import Store, utcnow
from macro_lab.transforms import MEASURES, measures_for, period_label

config.load_dotenv()

# Reference categorical slots 1-3 (validated all-pairs in light & dark); gray for the policy band.
SERIES = ["#257de0", "#f47230", "#00b894"]
BAND = "rgba(120,120,120,0.25)"
OVERVIEW_COLUMNS = {
    "Short-run": ["mom_pct", "qoq_saar_pct", "mom_chg", "chg_1m_pp", "chg_1m_bp", "chg_1q_pp", "chg_4w"],
    "Momentum": ["ann3m_pct", "avg3m_chg", "chg_3m_pp", "chg_3m_bp", "avg4w", "chg_13w", "avg4q"],
    "Year over year": ["yoy_pct", "chg_12m_pp", "chg_12m_bp", "chg_4q_pp", "chg_52w"],
}
SECTIONS = {
    "Growth": {
        "desks": ["growth"],
        "keys": [
            "GDP",
            "GDP_NOMINAL",
            "PCE_REAL",
            "INDPRO",
            "RETAIL_SALES",
            "HOUSING_STARTS",
            "PERMITS",
            "CORP_PROFITS",
            "PRODUCTIVITY",
            "GDPC_PCE",
            "GDPC_INVEST",
            "GDPC_EQUIP",
            "GDPC_IPP",
            "GDPC_INVENTORIES",
            "GDPC_NETEXP",
            "GDPC_GOV",
        ],
        "charts": [
            (
                "Real GDP growth",
                "percent",
                [("GDP", "qoq_saar_pct", "q/q annualized"), ("GDP", "yoy_pct", "y/y")],
            ),
            (
                "Activity, y/y",
                "percent",
                [
                    ("INDPRO", "yoy_pct", "Industrial production"),
                    ("PCE_REAL", "yoy_pct", "Real PCE"),
                    ("RETAIL_SALES", "yoy_pct", "Retail sales (nominal)"),
                ],
            ),
            (
                "Housing, 3-month average",
                "thousands, SAAR",
                [("HOUSING_STARTS", "avg3m", "Starts"), ("PERMITS", "avg3m", "Permits")],
            ),
        ],
    },
    "Inflation": {
        "desks": ["inflation"],
        "keys": [
            "PCE_PRICE",
            "PCE_CORE",
            "CPI",
            "CPI_CORE",
            "CPI_SHELTER",
            "CPI_SERV_EX_ENERGY",
            "CPI_CORE_GOODS",
            "CPI_ENERGY",
            "PPI_FD",
            "AHE",
            "ULC",
        ],
        "charts": [
            (
                "PCE and CPI inflation, y/y",
                "percent",
                [
                    ("PCE_PRICE", "yoy_pct", "Headline PCE (FOMC objective)"),
                    ("PCE_CORE", "yoy_pct", "Core PCE"),
                    ("CPI_CORE", "yoy_pct", "Core CPI"),
                ],
            ),
            (
                "Core PCE momentum",
                "percent",
                [
                    ("PCE_CORE", "ann3m_pct", "3m annualized"),
                    ("PCE_CORE", "ann6m_pct", "6m annualized"),
                    ("PCE_CORE", "yoy_pct", "y/y"),
                ],
            ),
            (
                "CPI components, y/y",
                "percent",
                [
                    ("CPI_SHELTER", "yoy_pct", "Shelter"),
                    ("CPI_SERV_EX_ENERGY", "yoy_pct", "Services less energy"),
                    ("CPI_CORE_GOODS", "yoy_pct", "Core goods"),
                ],
            ),
        ],
    },
    "Labor": {
        "desks": ["labor"],
        "keys": [
            "PAYROLLS",
            "UNRATE",
            "AHE",
            "CLAIMS_INITIAL",
            "CLAIMS_CONTINUING",
            "LFPR",
            "EPOP_PRIME",
            "AWH",
            "JOLTS_OPENINGS",
            "JOLTS_QUITS_RATE",
        ],
        "charts": [
            ("Payroll growth", "thousands per month", [("PAYROLLS", "avg3m_chg", "3-month average change")]),
            (
                "Unemployment rate",
                "percent",
                [("UNRATE", "value", "Unemployment rate"), ("UNRATE", "avg3m", "3m average")],
            ),
            ("Initial claims", "persons, 4-week average", [("CLAIMS_INITIAL", "avg4w", "Initial claims")]),
        ],
    },
    "Monetary & rates": {
        "desks": ["monetary"],
        "keys": ["FFR_UPPER", "FFR_LOWER", "EFFR", "SOFR", "UST3M", "UST2Y", "UST5Y", "UST10Y", "TIPS10Y"],
        "charts": [("Overnight rates", "percent", [("EFFR", "value", "EFFR"), ("SOFR", "value", "SOFR")])],
        "special": ["policy", "decomposition"],
    },
    "Household": {
        "desks": ["household"],
        "keys": [
            "DPI_REAL",
            "PCE_REAL",
            "SAVING_RATE",
            "CONSUMER_CREDIT",
            "DELINQ_CONSUMER",
            "PCE_GOODS_REAL",
            "PCE_SERVICES_REAL",
            "MORTGAGE30",
        ],
        "charts": [
            (
                "Real income vs real spending, y/y",
                "percent",
                [("DPI_REAL", "yoy_pct", "Real disposable income"), ("PCE_REAL", "yoy_pct", "Real PCE")],
            ),
            (
                "Personal saving rate",
                "percent of disposable income",
                [("SAVING_RATE", "value", "Saving rate")],
            ),
            (
                "Consumer credit outstanding, y/y",
                "percent",
                [("CONSUMER_CREDIT", "yoy_pct", "Consumer credit")],
            ),
            (
                "Consumer-loan delinquency, banks",
                "percent",
                [("DELINQ_CONSUMER", "value", "Delinquency rate")],
            ),
        ],
    },
    "Credit & liquidity": {
        "desks": ["credit", "liquidity"],
        "keys": ["MORTGAGE30", "SLOOS_CI", "FED_ASSETS", "RESERVES", "TGA", "ON_RRP"],
        "charts": [
            (
                "Mortgage rate vs 10-year Treasury",
                "percent",
                [("MORTGAGE30", "value", "30y mortgage (PMMS)"), ("UST10Y", "value", "10y Treasury")],
            ),
            ("Banks tightening C&I standards", "net percent", [("SLOOS_CI", "value", "Net % tightening")]),
            (
                "Reserves, TGA and reverse repo",
                "$ millions, Wednesday level",
                [
                    ("RESERVES", "value", "Reserves"),
                    ("TGA", "value", "TGA"),
                    ("ON_RRP", "value", "RRP (others)"),
                ],
            ),
            ("Federal Reserve total assets", "$ millions", [("FED_ASSETS", "value", "Total assets")]),
        ],
    },
    "International (euro area)": {
        "desks": [],
        "note": "Euro area slice from the ECB Data Portal (source: ECB; HICP compiled by Eurostat). No assessment "
        "rules yet; other economies are planned in docs/international.md. Euro yields are Svensson spot rates, "
        "not par yields: compare with US yields cautiously.",
        "keys": [
            "EA_HICP_YOY",
            "EA_HICP_SA",
            "EA_HICP_CORE_SA",
            "ECB_DFR",
            "EA_AAA_2Y",
            "EA_AAA_10Y",
            "EA_GOV_10Y",
            "EURUSD",
        ],
        "charts": [
            (
                "Euro area vs US headline inflation",
                "percent, y/y",
                [("EA_HICP_YOY", "value", "Euro area HICP"), ("PCE_PRICE", "yoy_pct", "US PCE")],
            ),
            (
                "Policy rates",
                "percent",
                [("ECB_DFR", "value", "ECB deposit rate"), ("EFFR", "value", "US EFFR")],
            ),
            (
                "10-year yields",
                "percent",
                [
                    ("EA_AAA_10Y", "value", "Euro AAA 10y (spot)"),
                    ("EA_GOV_10Y", "value", "Euro all issuers 10y (spot)"),
                    ("UST10Y", "value", "US 10y (par)"),
                ],
            ),
            ("EUR/USD (ECB reference rate)", "US dollars per euro", [("EURUSD", "value", "EUR/USD")]),
        ],
    },
}
PAGES = [
    "Overview",
    *SECTIONS,
    "Research",
    "Global",
    "Financial conditions",
    "Calendar",
    "Journal & hypotheses",
    "Reports",
    "Coverage & provenance",
]

st.set_page_config(page_title="Macro Research Lab", layout="wide")


@st.cache_data(ttl=300)
def load():
    if not config.db_path().exists():
        return None
    with Store(read_only=True) as s:
        c = context(s)
        payload = assess(s, ctx=c)
        now = utcnow()
        data = {
            "snaps": c.s,
            "frames": c.t,
            "payload": payload,
            "tensions": T.investigate(c),
            "hyp": H.evaluate(s),
            "hyp_hist": s.hypothesis_evaluations(),
            "coverage": s.coverage(),
            "runs": s.runs(40),
            "jobs": s.jobs(30),
            "reports": s.reports(limit=200),
            "calendar": cal.releases(s, now - timedelta(days=14), now + timedelta(days=45), now),
            "revs": {i.key: s.vintages(i.key) for i in INDICATORS},
        }
    return data


def fig_base(title: str, yunit: str) -> go.Figure:
    f = go.Figure()
    f.update_layout(
        title=dict(text=f"{title}<br><sup>{yunit}</sup>", font=dict(size=14)),
        height=360,
        margin=dict(l=10, r=10, t=60, b=40),
        hovermode="x unified",
        legend=dict(orientation="h", y=-0.12, x=0, xanchor="left"),
        xaxis=dict(showgrid=False),
        yaxis=dict(gridcolor="rgba(128,128,128,0.15)", zeroline=True, zerolinecolor="rgba(128,128,128,0.4)"),
    )
    return f


def line(f: go.Figure, s: pd.Series, name: str, i: int, shape: str = "linear") -> None:
    f.add_trace(
        go.Scatter(
            x=s.index,
            y=s.values,
            name=name,
            mode="lines",
            line=dict(color=SERIES[i], width=2, shape=shape),
            connectgaps=False,
        )
    )


def chart(frames: dict, title: str, unit: str, spec: list[tuple[str, str, str]], start: pd.Timestamp) -> None:
    avail = [(k, m, lab) for k, m, lab in spec if not frames[k].empty and m in frames[k]]
    if not avail:
        st.caption(f"{title}: no data stored yet ({', '.join(sorted({k for k, _, _ in spec}))}).")
        return
    f = fig_base(title, unit)
    for i, (k, m, lab) in enumerate(avail):
        s = frames[k][m]
        line(f, s[s.index >= start], lab, i, "hv" if BY_KEY[k].frequency == Frequency.EVENT else "linear")
    f.update_layout(showlegend=len(avail) > 1)
    st.plotly_chart(f, width="stretch")


def _fmt_measure(ind, name: str, v: float | None) -> str:
    if v is None:
        return "—"
    m = next(m for m in MEASURES[ind.profile] if m.name == name)
    if m.unit == "bp":
        return f"{v:+.0f}bp ({m.label})"
    if m.unit == "k":
        return f"{v:+,.0f}k ({m.label})"
    if m.unit == "pp":
        return f"{v:+.2f}pp ({m.label})"
    if m.unit == "$mn":
        return f"{v / 1000:+,.0f}bn ({m.label})"
    if m.unit == "":
        return f"{v:,.2f} ({m.label})"
    return f"{v:+.2f}% ({m.label})"


def indicator_table(snaps: dict, keys: list[str]) -> None:
    rows = []
    for k in keys:
        i, s = BY_KEY[k], snaps[k]
        if not s.available:
            rows.append(
                {
                    "Indicator": i.name,
                    "Period": "—",
                    "Level": "no data stored yet",
                    "Source": i.source.value.upper(),
                }
            )
            continue
        r = {
            "Indicator": i.name,
            "Period": s.latest_period,
            "Level": f"{s.value:,.3f}" if abs(s.value) < 1e4 else f"{s.value:,.0f}",
        }
        for col, names in OVERVIEW_COLUMNS.items():
            r[col] = next((_fmt_measure(i, n, s.measures.get(n)) for n in names if n in s.measures), "—")
        r |= {
            "Units": i.units,
            "Freshness": s.freshness,
            "Source": f"{s.source.upper()} {i.source_series_id}",
            "Source published": str(s.source_published_at or "unknown")[:16],
            "First seen": f"{s.first_seen_at:%Y-%m-%d %H:%M} ({s.latest_change_kind})",
            "Missing (36m)": ", ".join(s.missing_recent),
        }
        rows.append(r)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def policy_charts(frames: dict, start: pd.Timestamp) -> None:
    f = fig_base("Fed funds target range vs 2y and 10y par yields", "percent")
    end = max(frames["UST10Y"].index.max(), frames["FFR_UPPER"].index.max())

    def steps(key: str) -> pd.Series:
        s = frames[key]["value"].dropna()
        s = s[s.diff() != 0]  # decision dates only
        s.loc[end] = s.iloc[-1]  # extend the current range to the latest data date
        prior = s[s.index < start]
        s = s[s.index >= start]
        if not prior.empty:
            s.loc[start] = prior.iloc[-1]
        return s.sort_index()

    lo, hi = steps("FFR_LOWER"), steps("FFR_UPPER")
    f.add_trace(
        go.Scatter(
            x=hi.index, y=hi.values, line=dict(width=0, shape="hv"), showlegend=False, hoverinfo="skip"
        )
    )
    f.add_trace(
        go.Scatter(
            x=lo.index,
            y=lo.values,
            fill="tonexty",
            fillcolor=BAND,
            line=dict(width=0, shape="hv"),
            name="Fed funds target range",
        )
    )
    line(f, frames["UST2Y"]["value"][lambda s: s.index >= start], "2y", 0)
    line(f, frames["UST10Y"]["value"][lambda s: s.index >= start], "10y", 1)
    st.plotly_chart(f, width="stretch")
    curve = (frames["UST10Y"]["value"] - frames["UST2Y"]["value"]).dropna() * 100
    f2 = fig_base("10y − 2y spread", "bp")
    line(f2, curve[curve.index >= start], "10y−2y", 2)
    f2.update_layout(showlegend=False)
    st.plotly_chart(f2, width="stretch")


def decomposition_chart(frames: dict, start: pd.Timestamp) -> None:
    if frames["TIPS10Y"].empty:
        return
    n, r = frames["UST10Y"]["value"], frames["TIPS10Y"]["value"]
    df = pd.DataFrame({"n": n, "r": r}).dropna()
    df = df[df.index >= start]
    f = fig_base("10-year nominal = real (TIPS) + inflation compensation", "percent")
    line(f, df["n"], "Nominal 10y", 0)
    line(f, df["r"], "Real 10y (TIPS)", 1)
    line(f, df["n"] - df["r"], "Inflation compensation (incl. risk & liquidity premia)", 2)
    st.plotly_chart(f, width="stretch")


def explorer(snaps: dict, frames: dict, keys: list[str], page: str) -> None:
    with st.expander("Indicator detail and provenance"):
        labels = {f"{BY_KEY[k].name} [{k}]": BY_KEY[k] for k in keys}
        ind = labels[st.selectbox("Indicator", list(labels), key=f"exp_{page}")]
        s, t = snaps[ind.key], frames[ind.key]
        st.markdown(
            f"**Meaning:** {ind.meaning or 'n/a'}  \n**Source:** {SOURCE_NAMES[ind.source]} · `{ind.source_series_id}` · "
            f"[source page]({ind.source_url})  \n**Units:** {ind.units} · {ind.seasonal_adjustment} · {ind.frequency.value}  \n"
            f"**Release cadence:** {ind.release or 'n/a'}  \n**Limitations:** {ind.notes or 'none recorded'}  \n"
            f"**Research questions:** {'; '.join(ind.research_questions) or 'n/a'}"
        )
        if t.empty:
            st.warning("No data stored for this indicator yet.")
            return
        st.markdown(
            f"History from {s.history_start} ({s.n_periods} obs); {s.n_revised_periods} periods with observed "
            f"revisions; freshness: {s.freshness}."
        )
        tbl = t.dropna(subset=["value"])
        if ind.frequency == Frequency.EVENT:
            tbl = tbl[tbl["value"].diff() != 0]
        tbl = tbl.tail(24).iloc[::-1].copy()
        tbl.index = [period_label(ind, x) for x in tbl.index]
        st.dataframe(
            tbl.rename(columns={m.name: m.label for m in measures_for(ind)}).round(3), width="stretch"
        )


data = load()
if data is None:
    st.error(f"No store at {config.db_path()}. Run `macro refresh` first.")
    st.stop()
snaps, frames, payload = data["snaps"], data["frames"], data["payload"]
secs = {s["key"]: s for s in payload["sections"]}
page = st.sidebar.radio("Section", PAGES)
years = st.sidebar.slider("Years shown in charts", 1, 40, 10)
start = pd.Timestamp.today() - pd.DateOffset(years=years)
st.sidebar.caption(f"Data as of {payload['data_as_of']} UTC · methodology `{payload['methodology_version']}`")
st.title(f"Macro Research Lab · {page}")
st.caption("Research only: no recommendations, no execution. Asset-class links are hypotheses.")

if page == "Overview":
    st.markdown("**Desk conditions** (no composite score)")
    for s in payload["sections"]:
        st.markdown(
            f"- **{s['title']}** ({s['confidence']} confidence): {s['condition'] or 'withheld (missing data)'}"
        )
    st.subheader("Hypotheses")
    st.markdown("\n".join(H.render(data["hyp"])))
    st.subheader("Next releases (14 days)")
    up = data["calendar"]
    if not up.empty:
        up = up[
            (up["status"] == "scheduled")
            & (pd.to_datetime(up["scheduled_at_utc"]) < utcnow() + timedelta(days=14))
        ]
        st.dataframe(
            up[["scheduled_local_et", "release_name", "reference_period", "source_agency", "schedule_basis"]],
            hide_index=True,
            width="stretch",
        )
    st.subheader("Policy rate and yields")
    policy_charts(frames, start)
    st.subheader("Data quality")
    dq = payload["data_quality"]
    st.markdown(
        f"- {dq['point_in_time_note']}\n- Not current: {', '.join(dq['not_current']) or 'none'}\n"
        f"- Unavailable: {', '.join(dq['unavailable']) or 'none'}"
    )

elif page in SECTIONS:
    cfg = SECTIONS[page]
    if cfg.get("note"):
        st.info(cfg["note"])
    for d in cfg["desks"]:
        with st.container(border=True):
            st.markdown("\n".join(render_section(secs[d], "###")))
    if "policy" in cfg.get("special", []):
        policy_charts(frames, start)
    if "decomposition" in cfg.get("special", []):
        decomposition_chart(frames, start)
    left, right = st.columns(2)
    for n, (title, unit, spec) in enumerate(cfg["charts"]):
        with left if n % 2 == 0 else right:
            chart(frames, title, unit, spec, start)
    st.subheader("Latest readings, recent changes and provenance")
    indicator_table(snaps, cfg["keys"])
    explorer(snaps, frames, cfg["keys"], page)

elif page == "Research":
    from macro_lab import cross_asset as XA
    from macro_lab import scenarios as SC
    from macro_lab import signals as SG

    st.markdown(
        "Signals, scenarios, historical studies and cross-asset transmission (docs/research-framework.md). "
        "Descriptive research only: no signal is validated as predictive, scenario counts are not probabilities, "
        "and nothing here is a trade or allocation recommendation."
    )
    with Store(read_only=True) as rs:
        as_of = rs.data_as_of()
        tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(
            ["Signals", "Scenarios", "Studies", "Cross-asset", "Uncertainty", "Shocks", "Sensitivities"]
        )
        with tab1:
            st.markdown(SG.render(SG.evaluate_all(rs), as_of))
            st.subheader("Signal history (append-only)")
            st.dataframe(SG.history(rs), hide_index=True, width="stretch")
        with tab2:
            st.markdown(SC.render(SC.assess(rs), as_of))
        with tab3:
            studies_dir = config.REPO_ROOT / "research" / "studies"
            files = sorted(studies_dir.glob("*.md"), reverse=True)
            if not files:
                st.info("No studies saved yet. Run `macro study all`.")
            else:
                pick = st.selectbox("Study", [f.name for f in files])
                st.markdown((studies_dir / pick).read_text())
        with tab4:
            st.markdown(XA.render(rs, as_of))
        with tab5:
            from macro_lab import uncertainty as UN

            st.markdown(
                "Latest observations next to the range that past revisions from the same release stage would imply "
                "(BEA archive, revisions to estimates at least 3 years old). **Not confidence intervals**; "
                "out-of-sample coverage is shown and is below nominal for most indicators."
            )
            st.markdown("\n".join(UN.render_current(rs)))
        with tab6:
            from macro_lab import shocks as SHK

            st.markdown(SHK.render(SHK.assess(rs), as_of))
        with tab7:
            from macro_lab import sensitivities as SEN

            st.markdown(SEN.render(rs, as_of))

elif page == "Global":
    from macro_lab import global_view as G

    with Store(read_only=True) as s:
        st.markdown(G.render(s, s.data_as_of()))

elif page == "Financial conditions":
    from macro_lab import financial_conditions as FC

    with Store(read_only=True) as s:
        st.markdown(FC.render(s, s.data_as_of()))

elif page == "Calendar":
    df = data["calendar"]
    st.markdown(
        "Scheduled times are the agencies' plans. Actual publication times are shown only when a source states "
        "them; `first_observed_at` is when this lab first stored the data (an upper bound)."
    )
    if df.empty:
        st.info("No calendar stored. Run `macro calendar --refresh`.")
    else:
        show = df[
            [
                "scheduled_local_et",
                "status",
                "release_name",
                "reference_period",
                "source_agency",
                "data_source",
                "schedule_basis",
                "previous_scheduled_at",
                "actual_published_at",
                "first_observed_at",
                "first_seen_at",
            ]
        ]
        st.dataframe(show, hide_index=True, width="stretch")
    st.caption(
        "BLS calendar: bls.gov refuses automated clients. Save the BLS ICS to data/calendars/bls.ics to import it."
    )

elif page == "Journal & hypotheses":
    st.subheader("Tracked hypotheses (frozen definitions)")
    for h in H.HYPOTHESES:
        st.markdown(
            f"**{h.hypothesis_id}. {h.title}** — created {h.created_at}, horizon {h.horizon}, "
            f"sha256 `{h.sha256[:12]}`  \n{h.statement}  \n_Invalidation:_ {h.invalidation}  \n"
            f"_Evaluation rule:_ {H.EVALUATION_RULES[h.hypothesis_id]}"
        )
    st.markdown("\n".join(H.render(data["hyp"])))
    st.subheader("Evaluation history (append-only)")
    st.dataframe(data["hyp_hist"], hide_index=True, width="stretch")
    st.subheader("Research tensions")
    st.markdown("\n".join(T.render(data["tensions"], "####")))
    st.subheader("Journal")
    for p in sorted((config.REPO_ROOT / "research" / "journal").glob("*.md"), reverse=True):
        with st.expander(p.name):
            st.markdown(p.read_text())

elif page == "Reports":
    rep = data["reports"]
    if rep.empty:
        st.info("No reports recorded yet. Run `macro daily` / `macro weekly`.")
    else:
        kind = st.selectbox("Kind", ["all", *sorted(rep["kind"].unique())])
        view = rep if kind == "all" else rep[rep["kind"] == kind]
        st.dataframe(view, hide_index=True, width="stretch")
        pick = st.selectbox("Open", view["path"].tolist())
        p = config.REPO_ROOT / pick
        if p.exists() and p.suffix == ".md":
            st.markdown(p.read_text())
        elif p.exists():
            st.code(p.read_text()[:20000], language="json")
    legacy = sorted(Path(config.reports_dir()).glob("*.md"))
    if legacy:
        st.caption("v0.1 reports: " + ", ".join(x.name for x in legacy))

else:
    st.subheader("Stored coverage")
    st.dataframe(data["coverage"], hide_index=True, width="stretch")
    st.subheader("Explicitly missing coverage")
    st.markdown("\n".join(f"- {g}" for g in KNOWN_GAPS))
    st.subheader("Observed revisions (forward-observed vintages)")
    nrev = {k: len(v) for k, v in data["revs"].items() if not v.empty}
    if nrev:
        k = st.selectbox("Series", list(nrev))
        st.dataframe(data["revs"][k], hide_index=True, width="stretch")
    else:
        st.caption(
            "No revisions observed yet. Backfilled history is latest-vintage; revisions are recorded from the "
            "first refresh onward."
        )
    st.subheader("Scheduled jobs")
    st.dataframe(data["jobs"], hide_index=True, width="stretch")
    st.subheader("Ingest runs")
    st.dataframe(data["runs"], hide_index=True, width="stretch")

st.divider()
st.caption(" · ".join(payload["attribution"]))
