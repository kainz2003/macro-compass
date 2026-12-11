"""All 30 economies in one dataset (docs/economies.json) for the Economies dashboard.

Joins, per economy (globaldata.ECONOMIES, the 30-economy universe; no duplicates):
  * production macro model (docs/data.json): composite score, rank, cycle phase, growth/inflation quadrant - the 20
    economies scored by the production model; the other 10 are listed as not scored by the current production model;
  * global panel (docs/research/global/macro_panel.json): IMF WEO growth, inflation, unemployment, fiscal balance, debt,
    current account (current year: estimate/forecast as labelled by status), World Bank actuals, OECD CLI, BIS policy rate;
  * market data (docs/market): country ETF performance, currency vs USD, US Treasury yields;
  * calendar (docs/calendar.json): next major release.
Every field carries its source and observation date; a field with no free source is listed under `unavailable` with
the reason, never filled.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import globaldata as gd, history
from .yahoo import utcnow

UNAVAILABLE = {
    "core_inflation": "no free cross-country source wired in (OECD/national sources planned); US core CPI is in the US context",
    "wage_growth": "no free harmonised cross-country source wired in",
    "pmi": "PMIs are proprietary (S&P Global / ISM); not redistributable",
    "industrial_production": "no free harmonised cross-country source wired in",
    "retail_sales": "no free harmonised cross-country source wired in",
    "bond_yield_10y": "Yahoo publishes a usable 10-year yield series only for the US (^TNX)",
}


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _annual(panel: dict, key: str, year: int) -> dict | None:
    s = (panel or {}).get("series", {}).get(key)
    if not s:
        return None
    obs = {o[0]: o for o in s["obs"]}
    o = obs.get(str(year)) or obs.get(str(year - 1))
    if not o:
        return None
    return {"value": o[1], "period": o[0], "status": o[2] if len(o) > 2 else None, "source": s.get("source")}


def _latest(panel: dict, key: str) -> dict | None:
    s = (panel or {}).get("series", {}).get(key)
    if not s or not s["obs"]:
        return None
    o = s["obs"][-1]
    return {"value": o[1], "period": o[0], "status": o[2] if len(o) > 2 else None, "source": s.get("source")}


def _trend(panel: dict, key: str, year: int, n: int = 12) -> list:
    s = (panel or {}).get("series", {}).get(key)
    return [[o[0], o[1], o[2] if len(o) > 2 else None] for o in (s or {}).get("obs", []) if year - n <= int(o[0]) <= year + 1] if s else []


def build(docs: Path, today: date | None = None) -> dict:
    today = today or date.today()
    y = today.year
    data = _load(docs / "data.json") or {}
    panel = _load(docs / "research/global/macro_panel.json") or {}
    dash = _load(docs / "market/dashboard.json") or {}
    cal = _load(docs / "calendar.json") or {}
    from .market import COUNTRY_CCY, gd_etf30
    prod = {c["iso3"]: c for c in data.get("countries", [])}
    etf = {c["iso3"]: c for c in dash.get("countries", [])}
    fx = {r["pair"].split("/")[0]: r for r in dash.get("fx", [])}
    rates = {r["symbol"]: r for r in dash.get("rates", [])}
    nxt = {}
    for e in sorted(cal.get("events", []), key=lambda e: e["time_utc"]):
        if e["time_utc"][:10] >= today.isoformat() and e.get("importance", 0) >= 2:
            for iso in e.get("countries", []):
                nxt.setdefault(iso, {"event": e["event"], "time_utc": e["time_utc"], "local_time": e.get("local_time")})
    rows = []
    for iso, (name, region, ccy, *_rest) in gd.ECONOMIES.items():
        p = prod.get(iso) or {}
        g = lambda ind: _annual(panel, f"IMF:{ind}:{iso}", y)  # noqa: E731
        ccy_perf = fx.get(COUNTRY_CCY.get(iso)) if COUNTRY_CCY.get(iso) != "USD" else {"returns": {}, "note": "base currency"}
        row = {"iso3": iso, "name": name, "region": region, "currency": ccy, "etf": gd_etf30().get(iso),
               "production_model": {"scored": bool(p), "score": p.get("score"), "rank": p.get("rank"), "phase": p.get("phase"),
                                    "quadrant": p.get("quadrant"), "coverage": p.get("coverage"),
                                    "note": None if p else "not scored by the current production macro model (20 economies); see Stage 2"},
               "gdp_growth": g("NGDP_RPCH"), "inflation": g("PCPIPCH"), "unemployment": g("LUR"),
               "fiscal_balance": g("GGXCNL_NGDP"), "government_debt": g("GGXWDG_NGDP"), "current_account": g("BCA_NGDPD"),
               "gdp_growth_actual": _latest(panel, f"WB:NY.GDP.MKTP.KD.ZG:{iso}"), "inflation_actual": _latest(panel, f"WB:FP.CPI.TOTL.ZG:{iso}"),
               "leading_indicator": _latest(panel, f"OECD:CLI:{iso}"), "policy_rate": _latest(panel, f"BIS:CBPOL:{iso}"),
               "equity": {k: etf.get(iso, {}).get(k) for k in ("etf", "last", "change_pct", "bar_date", "returns")} if iso in etf else None,
               "currency_vs_usd": {"returns": (ccy_perf or {}).get("returns"), "bar_date": (ccy_perf or {}).get("bar_date")} if ccy_perf else None,
               "bond_yield_10y": ({"value": rates["^TNX"].get("last"), "period": rates["^TNX"].get("bar_date"), "source": "Yahoo (^TNX)"}
                                  if iso == "USA" and "^TNX" in rates else None),
               "next_event": nxt.get(iso) or (nxt.get("EUR") if iso in ("DEU", "FRA", "ITA", "ESP", "NLD", "BEL") else None),
               "trend": {"gdp_growth": _trend(panel, f"IMF:NGDP_RPCH:{iso}", y), "inflation": _trend(panel, f"IMF:PCPIPCH:{iso}", y)},
               "unavailable": {k: v for k, v in UNAVAILABLE.items() if not (k == "bond_yield_10y" and iso == "USA")}}
        dates = [v["period"] for v in (row["gdp_growth_actual"], row["inflation_actual"], row["leading_indicator"], row["policy_rate"]) if v]
        row["latest_observation"] = max(dates) if dates else None
        gr, inf = row["gdp_growth"], row["inflation"]
        tr = [v for _, v, st in row["trend"]["gdp_growth"] if st and "actual" in st]
        if gr and inf and tr:
            row["quadrant_imf"] = {"growth_vs_trend": gr["value"] - sum(tr[-10:]) / len(tr[-10:]), "inflation": inf["value"],
                                   "basis": "IMF current-year growth minus its 10-year actual average; IMF inflation"}
        rows.append(row)
    assert len({r["iso3"] for r in rows}) == len(rows) == len(gd.ECONOMIES)
    doc = {"meta": {"generated": utcnow(), "economies": len(rows), "production_scored": sum(r["production_model"]["scored"] for r in rows),
                    "panel_generated": (panel.get("meta") or {}).get("generated"), "market_generated": (dash.get("meta") or {}).get("generated"),
                    "sources": {"IMF": "WEO DataMapper (estimates/forecasts as labelled)", "World Bank": "WDI (CC BY 4.0)", "OECD": "CLI",
                                "BIS": "WS_CBPOL", "Yahoo": "ETF, FX and US yields (end-of-day)", "Macro Compass": "production macro model"}},
           "economies": rows}
    history.write_json_atomic(docs / "economies.json", history.clean(doc))
    return {"economies": len(rows), "production_scored": doc["meta"]["production_scored"]}


if __name__ == "__main__":
    print(build(Path("docs")))
