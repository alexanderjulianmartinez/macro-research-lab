"""Comparative global view (methodology `global-comparison-v1`).

Side-by-side growth, inflation, labour, policy, yields, FX and industrial production for the US, euro area, UK,
Japan, Canada and China from official sources. Economies are always listed in the same fixed order; there is NO
ranking and NO composite score. Every concept carries a comparability note, because similar-looking indicators
differ in definition (e.g. Japan's "core" CPI includes energy; Canada's core is a trimmed mean; UK unemployment is
OECD-harmonised; China GDP y/y is computed by NBS on unadjusted data; 10y yields are par, spot or monthly averages).
Unavailable cells are shown as unavailable with the reason — nothing is substituted.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from macro_lab.registry import BY_KEY
from macro_lab.research import tools as T
from macro_lab.store import Store

METHOD = "global-comparison-v1"
ECONOMIES = {
    "US": "United States",
    "EA": "Euro area",
    "GB": "United Kingdom",
    "JP": "Japan",
    "CA": "Canada",
    "CN": "China",
}


@dataclass(frozen=True)
class Cell:
    key: str | None
    field: str = "value"
    label: str = ""
    transform: str = ""  # "" | "annualize_qoq" | "invert_fx"
    unavailable: str = ""


C = Cell
U = lambda reason: Cell(None, unavailable=reason)  # noqa: E731

CONCEPTS: dict[str, tuple[str, str, dict[str, Cell]]] = {
    "gdp_yoy": (
        "Real GDP growth, y/y (%)",
        "Expenditure-based real GDP from national accounts; China: NBS y/y on unadjusted data (OECD); euro area "
        "EA21 fixed composition. Benchmarks and seasonal adjustment differ.",
        {
            "US": C("GDP", "yoy_pct"),
            "EA": C("EA_GDP_REAL", "yoy_pct"),
            "GB": C("OECD_GB_GDP_REAL", "yoy_pct"),
            "JP": C("JP_GDP_REAL", "yoy_pct"),
            "CA": C("CA_GDP_REAL", "yoy_pct"),
            "CN": C("OECD_CN_GDP_YOY", "value"),
        },
    ),
    "gdp_qoq_saar": (
        "Real GDP growth, q/q annualized (%)",
        "Annualized from SA levels; China q/q SA (NBS via OECD) annualized by this lab.",
        {
            "US": C("GDP", "qoq_saar_pct"),
            "EA": C("EA_GDP_REAL", "qoq_saar_pct"),
            "GB": C("OECD_GB_GDP_REAL", "qoq_saar_pct"),
            "JP": C("JP_GDP_REAL", "qoq_saar_pct"),
            "CA": C("CA_GDP_REAL", "qoq_saar_pct"),
            "CN": C("OECD_CN_GDP_QOQ", "value", transform="annualize_qoq"),
        },
    ),
    "cpi_yoy": (
        "Headline consumer inflation, y/y (%)",
        "US CPI-U; euro area HICP (excludes owner-occupied housing); UK CPI (OECD); Japan official CPI y/y; "
        "Canada CPI from the SA index; China CPI y/y (NBS). US policy target is PCE, not CPI.",
        {
            "US": C("CPI", "yoy_pct"),
            "EA": C("EA_HICP_YOY", "value"),
            "GB": C("OECD_GB_CPI_YOY", "value"),
            "JP": C("JP_CPI_YOY", "value"),
            "CA": C("CA_CPI", "yoy_pct"),
            "CN": C("OECD_CN_CPI_YOY", "value"),
        },
    ),
    "core_yoy": (
        "Core inflation, y/y (%)",
        "Definitions differ: US CPI less food & energy; euro area HICP excl. energy, food, alcohol & tobacco; "
        "UK CPI less food & energy (OECD); Japan CPI less fresh food & energy ('core-core'); Canada CPI-trim "
        "(trimmed mean, a different concept); China: no core series from a permitted source.",
        {
            "US": C("CPI_CORE", "yoy_pct"),
            "EA": C("EA_HICP_CORE_SA", "yoy_pct"),
            "GB": C("OECD_GB_CPI_CORE_YOY", "value"),
            "JP": C("JP_CPI_XFE", "yoy_pct"),
            "CA": C("CA_CPI_TRIM", "value"),
            "CN": U("no permitted source (NBS database blocked)"),
        },
    ),
    "unrate": (
        "Unemployment rate (%)",
        "National labour force surveys with different age bounds and job-search definitions (US 16+, euro area "
        "15-74, UK OECD-harmonised 15+, Canada 15+); levels are not strictly comparable — compare changes.",
        {
            "US": C("UNRATE"),
            "EA": C("EA_UNRATE"),
            "GB": C("OECD_GB_UNRATE"),
            "JP": C("JP_UNRATE"),
            "CA": C("CA_UNRATE"),
            "CN": U("no permitted source (NBS database blocked)"),
        },
    ),
    "unrate_12m": (
        "Unemployment rate, change over 12 months (pp)",
        "As above.",
        {
            "US": C("UNRATE", "chg_12m_pp"),
            "EA": C("EA_UNRATE", "chg_12m_pp"),
            "GB": C("OECD_GB_UNRATE", "chg_12m_pp"),
            "JP": C("JP_UNRATE", "chg_12m_pp"),
            "CA": C("CA_UNRATE", "chg_12m_pp"),
            "CN": U("no permitted source"),
        },
    ),
    "policy": (
        "Policy rate (%)",
        "Fed: target range upper limit; ECB: deposit facility rate; BoE Bank Rate, BoJ guideline and China "
        "1-year Loan Prime Rate via BIS (China's main policy rate is now the 7-day reverse repo, not available); "
        "BoC overnight target. Step series show the effective date of the latest decision, which can be a few days ahead.",
        {
            "US": C("FFR_UPPER"),
            "EA": C("ECB_DFR"),
            "GB": C("BIS_POLICY_GB"),
            "JP": C("BIS_POLICY_JP"),
            "CA": C("CA_POLICY_RATE"),
            "CN": C("BIS_POLICY_CN"),
        },
    ),
    "policy_12m": (
        "Policy rate, change over 12 months (bp)",
        "As above.",
        {
            e: C(k, "chg_12m_bp")
            for e, k in (
                ("US", "FFR_UPPER"),
                ("EA", "ECB_DFR"),
                ("GB", "BIS_POLICY_GB"),
                ("JP", "BIS_POLICY_JP"),
                ("CA", "CA_POLICY_RATE"),
                ("CN", "BIS_POLICY_CN"),
            )
        },
    ),
    "y2": (
        "2-year government yield (%)",
        "US Treasury par yield; euro area AAA-curve spot yield (ECB); JGB constant-maturity (MOF). Par vs spot "
        "conventions differ by a few bp.",
        {
            "US": C("UST2Y"),
            "EA": C("EA_AAA_2Y"),
            "GB": U("BoE data blocked (HTTP 403)"),
            "JP": C("JP_GOV_2Y"),
            "CA": U("BoC yields are CanDeal data; reuse not authorized"),
            "CN": U("ChinaBond data proprietary"),
        },
    ),
    "y10": (
        "10-year government yield (%)",
        "US par; euro area all-issuer spot (ECB); UK monthly average long-term yield (OECD, not daily); JGB "
        "constant maturity.",
        {
            "US": C("UST10Y"),
            "EA": C("EA_GOV_10Y"),
            "GB": C("OECD_GB_IRLT"),
            "JP": C("JP_GOV_10Y"),
            "CA": U("BoC yields are CanDeal data; reuse not authorized"),
            "CN": U("ChinaBond data proprietary; OECD series provenance ambiguous (not registered)"),
        },
    ),
    "ip_yoy": (
        "Industrial production, y/y (%)",
        "Coverage differs: US total IP (incl. utilities); euro area B-D; UK B-E (OECD); Japan mining & "
        "manufacturing (excl. utilities); Canada value-added aggregate (chained dollars).",
        {
            "US": C("INDPRO", "yoy_pct"),
            "EA": C("EA_IP", "yoy_pct"),
            "GB": C("OECD_GB_IP", "yoy_pct"),
            "JP": C("JP_IP", "yoy_pct"),
            "CA": C("CA_IP", "yoy_pct"),
            "CN": U("no permitted source (NBS database blocked)"),
        },
    ),
    "fx_12m": (
        "Currency vs US dollar, change over 12 months (%; + = currency appreciated vs USD)",
        "ECB reference EUR/USD; BoJ 17:00 JST USD/JPY; BoC daily average USD/CAD; BIS daily averages for GBP "
        "and CNY (CNY is managed; not the CFETS fixing). Quotes per USD are inverted to a common direction.",
        {
            "US": U("reference currency"),
            "EA": C("EURUSD", "chg_12m_pct"),
            "GB": C("BIS_USDGBP", "chg_12m_pct", transform="invert_fx"),
            "JP": C("USDJPY", "chg_12m_pct", transform="invert_fx"),
            "CA": C("USDCAD", "chg_12m_pct", transform="invert_fx"),
            "CN": C("BIS_USDCNY", "chg_12m_pct", transform="invert_fx"),
        },
    ),
}


def _cell(store: Store, cell: Cell, cache: dict) -> dict:
    if cell.key is None:
        return {"value": None, "period": None, "key": None, "status": cell.unavailable}
    if cell.key not in BY_KEY:
        return {"value": None, "period": None, "key": cell.key, "status": "not registered"}
    if cell.key not in cache:
        cache[cell.key] = T.frame(store, cell.key)
    f = cache[cell.key]
    if f.empty or cell.field not in f or f[cell.field].dropna().empty:
        return {"value": None, "period": None, "key": cell.key, "status": "no stored observations"}
    s = f[cell.field].dropna()
    v, t = float(s.iloc[-1]), s.index[-1]
    if cell.transform == "annualize_qoq":
        v = ((1 + v / 100) ** 4 - 1) * 100
    elif cell.transform == "invert_fx":
        v = (1 / (1 + v / 100) - 1) * 100
    return {
        "value": v,
        "period": T.fmt_period(t)
        if BY_KEY[cell.key].frequency.value == "quarterly"
        else str(pd.Timestamp(t).date()),
        "key": cell.key,
        "field": cell.field,
        "status": "ok",
        "first_seen": _first_seen(store, cell.key),
    }


def _first_seen(store: Store, key: str) -> str | None:
    try:
        r = store.con.execute(
            "SELECT max(observed_at) FROM observations WHERE series_key = ?", [key]
        ).fetchone()
        return None if r is None or r[0] is None else str(pd.Timestamp(r[0]))[:16]
    except Exception:  # noqa: BLE001
        return None


def table(store: Store) -> dict[str, dict[str, dict]]:
    cache: dict = {}
    return {c: {e: _cell(store, cells[e], cache) for e in ECONOMIES} for c, (_, _, cells) in CONCEPTS.items()}


def divergences(tbl: dict) -> list[dict]:
    """Differences vs the US for policy rates, real policy rates and 2y yields (descriptive)."""
    out = []
    us = {c: tbl[c]["US"]["value"] for c in ("policy", "cpi_yoy", "y2", "y10")}
    for e in ECONOMIES:
        if e == "US":
            continue
        row = {"economy": ECONOMIES[e]}
        p, i = tbl["policy"][e]["value"], tbl["cpi_yoy"][e]["value"]
        row["policy_minus_us_pp"] = None if p is None or us["policy"] is None else p - us["policy"]
        rp = None if p is None or i is None else p - i
        rus = None if us["policy"] is None or us["cpi_yoy"] is None else us["policy"] - us["cpi_yoy"]
        row["real_policy_rate_pp"] = rp
        row["real_policy_minus_us_pp"] = None if rp is None or rus is None else rp - rus
        y2 = tbl["y2"][e]["value"]
        row["y2_minus_us_pp"] = None if y2 is None or us["y2"] is None else y2 - us["y2"]
        y10 = tbl["y10"][e]["value"]
        row["y10_minus_us_pp"] = None if y10 is None or us["y10"] is None else y10 - us["y10"]
        row["fx_12m_pct"] = tbl["fx_12m"][e]["value"]
        out.append(row)
    return out


def transmission(store: Store) -> list[dict]:
    """Co-movement of weekly changes in 10y yields with US Treasuries over the last 2 years (descriptive)."""
    base = T.frame(store, "UST10Y")
    if base.empty:
        return []
    us = base["value"].resample("W-FRI").last().diff()
    us = us[us.index >= us.index.max() - pd.DateOffset(years=2)]
    out = []
    for e, k in (("EA", "EA_GOV_10Y"), ("JP", "JP_GOV_10Y")):
        f = T.frame(store, k)
        if f.empty:
            continue
        o = f["value"].resample("W-FRI").last().diff().reindex(us.index)
        d = pd.concat([us, o], axis=1).dropna()
        if len(d) < 26:
            continue
        beta = np.polyfit(d.iloc[:, 0], d.iloc[:, 1], 1)[0]
        out.append(
            {
                "economy": ECONOMIES[e],
                "series": k,
                "weeks": len(d),
                "corr_weekly_changes": d.corr().iloc[0, 1],
                "beta_to_us_10y": beta,
            }
        )
    return out


def assessments(tbl: dict) -> dict[str, list[str]]:
    """Per-economy descriptive sentences (no ranking, no score)."""
    out = {}
    for e in ECONOMIES:
        lines = []
        g, gq = tbl["gdp_yoy"][e], tbl["gdp_qoq_saar"][e]
        if g["value"] is not None:
            lines.append(
                f"Real GDP {g['value']:+.1f}% y/y ({g['period']})"
                + (f", {gq['value']:+.1f}% q/q annualized" if gq["value"] is not None else "")
                + "."
            )
        h, c = tbl["cpi_yoy"][e], tbl["core_yoy"][e]
        if h["value"] is not None:
            lines.append(
                f"Headline inflation {h['value']:.1f}% y/y ({h['period']})"
                + (f", core {c['value']:.1f}%" if c["value"] is not None else ", core unavailable")
                + f"; {'above' if h['value'] > 2.5 else 'below' if h['value'] < 1.5 else 'near'} 2%."
            )
        u, u12 = tbl["unrate"][e], tbl["unrate_12m"][e]
        if u["value"] is not None:
            lines.append(
                f"Unemployment {u['value']:.1f}% ({u['period']})"
                + (f", {u12['value']:+.1f}pp over 12 months" if u12["value"] is not None else "")
                + "."
            )
        p, p12 = tbl["policy"][e], tbl["policy_12m"][e]
        if p["value"] is not None:
            lines.append(
                f"Policy rate {p['value']:.2f}%"
                + (f" ({p12['value']:+.0f}bp over 12 months)" if p12["value"] is not None else "")
                + "."
            )
        fx = tbl["fx_12m"][e]
        if fx["value"] is not None:
            lines.append(f"Currency {fx['value']:+.1f}% vs USD over 12 months.")
        out[e] = lines
    return out


def _fmt(c: dict, unit: str) -> str:
    if c["value"] is None:
        return f"— ({c['status']})"
    d = 0 if unit == "bp" else 2 if unit == "%r" else 1
    return f"{c['value']:+.{d}f}" if unit in ("pp", "bp", "chg") else f"{c['value']:.{d}f}"


UNITS = {
    "gdp_yoy": "chg",
    "gdp_qoq_saar": "chg",
    "cpi_yoy": "%",
    "core_yoy": "%",
    "unrate": "%",
    "unrate_12m": "pp",
    "policy": "%r",
    "policy_12m": "bp",
    "y2": "%r",
    "y10": "%r",
    "ip_yoy": "chg",
    "fx_12m": "chg",
}


def render(store: Store, as_of) -> str:
    tbl = table(store)
    out = [
        f"# Comparative global report — {as_of}",
        "",
        f"Methodology `{METHOD}`. Official sources only (docs/international.md). Economies appear in a fixed "
        "order; **no ranking and no composite score**. Similar-looking indicators differ in definition — read the "
        "comparability note under each table row. Unavailable cells state why; nothing is substituted.",
        "",
        "## Side by side",
        "",
        "| Concept | " + " | ".join(ECONOMIES.values()) + " |",
        "|---|" + "---|" * len(ECONOMIES),
    ]
    for c, (label, _, _) in CONCEPTS.items():
        out.append(f"| {label} | " + " | ".join(_fmt(tbl[c][e], UNITS[c]) for e in ECONOMIES) + " |")
    out += [
        "",
        "## Release freshness (period of the latest observation)",
        "",
        "| Concept | " + " | ".join(ECONOMIES.values()) + " |",
        "|---|" + "---|" * len(ECONOMIES),
    ]
    for c in ("gdp_yoy", "cpi_yoy", "unrate", "policy", "y10", "ip_yoy"):
        out.append(
            f"| {CONCEPTS[c][0]} | " + " | ".join(tbl[c][e]["period"] or "—" for e in ECONOMIES) + " |"
        )
    out += ["", "## Comparability notes", ""] + [
        f"- **{label}**: {note}" for label, note, _ in CONCEPTS.values()
    ]
    out += ["", "## Regional assessments (descriptive)", ""]
    for e, lines in assessments(tbl).items():
        out.append(f"**{ECONOMIES[e]}.** " + (" ".join(lines) or "No data."))
        out.append("")
    out += [
        "## Divergences from the United States",
        "",
        "| Economy | Policy − US (pp) | Real policy rate (policy − headline, pp) | Real policy − US (pp) | 2y − US "
        "(pp) | 10y − US (pp) | Currency vs USD, 12m (%) |",
        "|---|---|---|---|---|---|---|",
    ]

    def f(x, d=2):
        return "—" if x is None else f"{x:+.{d}f}"

    for r in divergences(tbl):
        out.append(
            f"| {r['economy']} | {f(r['policy_minus_us_pp'])} | {f(r['real_policy_rate_pp'])} | "
            f"{f(r['real_policy_minus_us_pp'])} | {f(r['y2_minus_us_pp'])} | {f(r['y10_minus_us_pp'])} | "
            f"{f(r['fx_12m_pct'], 1)} |"
        )
    out += [
        "",
        "Real policy rates use headline inflation as published (backward-looking); yield conventions differ "
        "(par vs spot vs monthly average).",
        "",
        "## Cross-border transmission (descriptive)",
        "",
    ]
    tr = transmission(store)
    if tr:
        out += [
            "| Economy | 10y series | Weeks | Correlation of weekly changes with US 10y | Beta to US 10y |",
            "|---|---|---|---|---|",
        ]
        out += [
            f"| {r['economy']} | {r['series']} | {r['weeks']} | {r['corr_weekly_changes']:.2f} | "
            f"{r['beta_to_us_10y']:.2f} |"
            for r in tr
        ]
        out.append(
            "\nCo-movement over the last two years; it does not identify the direction of causation or common "
            "global drivers."
        )
    out += [
        "",
        "## Coverage gaps",
        "",
        "- UK daily gilts and BoE data (HTTP 403); ONS direct access needs an organisation contact in the "
        "User-Agent (not sent without approval).",
        "- Canadian government bond yields (CanDeal data; reuse not authorized).",
        "- China: industrial production, unemployment, core CPI, 7-day reverse repo rate, CFETS fixing and daily "
        "government bond yields (no permitted source).",
        "- Japan IP history starts 2018 (no splice to older bases).",
    ]
    return "\n".join(out) + "\n"


def export_rows(store: Store) -> list[dict]:
    tbl = table(store)
    rows = []
    for e, lines in assessments(tbl).items():
        if e == "US":
            continue  # the US is covered by the desk assessments
        ev, missing = [], []
        for c, (label, _, _) in CONCEPTS.items():
            cell = tbl[c][e]
            if cell["value"] is None:
                if cell["status"] != "reference currency":
                    missing.append(f"{ECONOMIES[e]}: {label} — {cell['status']}")
                continue
            src = BY_KEY[cell["key"]].source.value
            ev.append(
                {
                    "indicator": cell["key"],
                    "measure": cell.get("field", "value"),
                    "value": cell["value"],
                    "display": f"{cell['value']:.2f}",
                    "period": cell["period"],
                    "source": src,
                    "first_seen_at": cell.get("first_seen"),
                    "vintage_kind": None,
                }
            )
        rows.append(
            {
                "geography": e,
                "title": f"{ECONOMIES[e]}: current conditions (descriptive)",
                "summary": " ".join(lines) + " Comparability caveats apply (see global report); no ranking.",
                "evidence": ev,
                "caveats": [n for _, n, _ in CONCEPTS.values()][:4],
                "missing": missing,
            }
        )
    return rows
