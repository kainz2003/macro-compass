"""RESEARCH LAYER: point-in-time validation of the research ranking against the production ranking.

Nothing here can change a production score, weight or proposal. Output: docs/research/research_ranking_validation.json.

REPLAY (every input is what was knowable at each month-end; the production code is reused unchanged)
  Filings      SEC Company Facts history truncated to versions filed strictly BEFORE the date (financials.known rule:
               usable from the next day). The truncated history is what valuation and quality see, so their
               multi-year medians cannot read later filings.
  Records      stockscore.build_pit (archetype, lifecycle, data state) -> metrics.inputs_pit -> valuation.value_all ->
               quality.assess: the production valuation-6b and quality code, run as of the date.
  Prices       daily split-adjusted bars up to the date. Filed share counts (and diluted EPS) are put on the same
               split-adjusted basis with the splits after each figure's period end (financials.shares_as_of rule), so a
               split between a filing and the date cannot distort value per share.
  Rates        10-year Treasury from the point-in-time store (docs/research/pit/macro.json), known by the date.
  Not point in time (stated): provider beta (so each archetype's default beta is used, as production does when no beta
               exists), industry classification and the identifier flags (today's), the transmission links and stress
               presets (today's judgemental configuration).
COMPARATORS (docs/data.json is the production ranking; its exact history cannot be reconstructed)
  stock-v1 partial  the production stock-v1 formula with only inputs that have dated history (stockresearch.v1_partial):
                    momentum, quality, value on SEC trailing earnings yield; the analyst factor has no history and the
                    regime tilt needs dated macro (not stored here), so both are dropped.
  stock-v2          the stock-v2 point-in-time score (research model, shown for context).
WINDOW
  Every month-end from 12 months after the first stored price (2021-12-13), so >= 252 daily bars can exist. The v4 code
  promotes any level >= 5 company that passes the eligibility gates (company_ranking.rank_entries), so the level-6
  3-year price requirement does not restrict the window; the v4 rules are replayed exactly as coded.
PROTOCOL (fixed before the run; no parameter is chosen from these results)
  Horizons 1, 3, 6 months; total return (dividend-adjusted closes). Monthly Spearman rank IC on the research-eligible
  set for each model (like-for-like); Newey-West t with h-1 lags; top-10 equal-weight minus eligible equal-weight
  spread; rank correlation and top-10 overlap between research and production. Zero trading costs. Per-component ICs
  are reported as diagnostics only; no weight or rule is chosen from them.
BIASES THAT REMAIN (stated in the output)
  Survivorship: the universe is today's companies (failed or delisted firms are absent; usually flattering).
  Short sample: the faithful window has about two years of monthly observations; results are not significant evidence
  either way unless the statistics say so.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import company_ranking as C
from . import financials as fm
from . import metrics as mt
from . import quality as Q
from . import stockresearch as SR
from . import stockscore
from . import valuation as V
from .stats import newey_west_t

HORIZONS = (1, 3, 6)
TOP_N = 10


def hist_as_of(hist: dict, asof: str) -> dict:
    """the filing history an investor could see on `asof`: versions filed strictly before the date"""
    out = {}
    for item, v in (hist or {}).items():
        obs = {end: [x for x in vers if x[0] < asof] for end, vers in (v.get("obs") or {}).items()}
        obs = {k: x for k, x in obs.items() if x}
        if obs:
            out[item] = dict(v, obs=obs)
    return out


def split_basis(I: dict, splits: list) -> dict:
    """filed share counts (x) and diluted EPS (/) restated to the split-adjusted price basis, each with the splits after its
    own period end; a no-op when no split followed the figure"""
    meta = I.get("fmeta") or {}
    for part, key, mul in (("inst", "shares_outstanding", True), ("flow", "shares_diluted", True), ("flow", "eps_diluted", False)):
        x, end = (I.get(part) or {}).get(key), (meta.get(key) or {}).get("end")
        if x is not None and end:
            k = fm.split_factor_after(splits, end)
            if k != 1.0:
                I[part][key] = x * k if mul else x / k
    return I


def _bars(docs: Path, t: str) -> tuple[list, list]:
    p = Path(docs) / "market/prices" / f"{t.replace('/', '_')}.json"
    if not p.exists():
        return [], []
    d = json.loads(p.read_text())
    return [b for b in d.get("bars", []) if b[4] is not None], [(s[0], float(s[1])) for s in d.get("splits") or []]


def _rf_series(docs: Path) -> list:
    p = Path(docs) / "research/pit/macro.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text())
    s = (d.get("series") or d).get("DGS10") or {}
    return sorted(([o[2], o[1]] for o in (s.get("obs") or []) if o[1] is not None and o[2]), key=lambda x: x[0])


def _known_rf(rf: list, asof: str) -> float | None:
    v = [x[1] for x in rf if x[0] <= asof]
    return float(v[-1]) / 100 if v else None


def dataset(docs: Path) -> dict:
    """the stored universe, prices and filings, organised as stockresearch.build_panel expects"""
    docs = Path(docs)
    data = json.loads((docs / "data.json").read_text())
    uni = [{"ticker": s["ticker"], "sector": s.get("sector"), "industry": s.get("industry"), "country": s.get("country")} for s in data["stocks"]]
    fund = json.loads((docs / "history/fundamentals.json").read_text()).get("companies", {})
    spy, _ = _bars(docs, "SPY")
    days = pd.DatetimeIndex([pd.Timestamp(b[0]) for b in spy])
    me = pd.Series(days, index=days).groupby(days.to_period("M")).max()
    last_full = me.iloc[-1] if days[-1] == me.iloc[-1] and days[-1].is_month_end else me.iloc[-2]   # drop a partial final month
    me = pd.DatetimeIndex([x for x in me if x <= last_full])
    bars, splits, adj, close = {}, {}, {}, {}
    for u in uni + [{"ticker": "SPY"}]:
        t = u["ticker"]
        b, sp = _bars(docs, t)
        if not b:
            continue
        bars[t], splits[t] = b, sp
        s_adj = pd.Series({pd.Timestamp(x[0]): (x[5] if len(x) > 5 and x[5] else x[4]) for x in b})
        s_cl = pd.Series({pd.Timestamp(x[0]): x[4] for x in b})
        adj[t], close[t] = s_adj.reindex(me), s_cl.reindex(me)
    tr, cl = pd.DataFrame(adj), pd.DataFrame(close)
    ucols = [u["ticker"] for u in uni if u["ticker"] in tr]
    sm = json.loads((docs / "universe/security_master.json").read_text())["securities"] if (docs / "universe/security_master.json").exists() else []
    ident = {r["ticker"] for r in sm if r.get("country_listing") in ("USA", None) and (r.get("figi") or r.get("cik") or r.get("isin"))}
    return {"universe": [u for u in uni if u["ticker"] in tr], "tr": tr[ucols], "close": cl[ucols], "spy": tr.get("SPY"), "splits": splits,
            "histories": {t: (fund.get(t) or {}).get("history") or {} for t in ucols}, "bars": bars, "ident": ident,
            "rf": _rf_series(docs), "tr_json": json.loads((docs / "transmission.json").read_text()) if (docs / "transmission.json").exists() else {}}


def research_as_of(D: dict, docs: Path, asof: str) -> dict:
    """the research ranking rebuilt with only information available on `asof`"""
    live = [u for u in D["universe"] if u["ticker"] in D["bars"]]
    H = {u["ticker"]: hist_as_of(D["histories"].get(u["ticker"]), asof) for u in live}
    B = {u["ticker"]: [b for b in D["bars"][u["ticker"]] if b[0] <= asof] for u in live}
    live = [u for u in live if B[u["ticker"]]]
    px_adj = {u["ticker"]: B[u["ticker"]][-1][4] for u in live}       # split-adjusted close (production convention)
    mom = {}
    for u in live:
        b = B[u["ticker"]]
        mom[u["ticker"]] = {"mom_12_1": b[-22][5] / b[-253][5] - 1 if len(b) >= 253 else None,
                            "mom_6m": b[-1][5] / b[-127][5] - 1 if len(b) >= 127 else None}
    rows = [{"ticker": u["ticker"], "sector": u["sector"], "industry": u.get("industry")} for u in live]
    res = stockscore.build_pit(rows, H, px_adj, mom, asof, D["splits"])
    Is = {t: split_basis(mt.inputs_pit(H[t], asof, px_adj[t], mom[t], D["splits"].get(t)), D["splits"].get(t)) for t in res}
    vals = V.value_all(res, Is, px_adj, {"rf": _known_rf(D["rf"], asof), "date": asof}, {u["ticker"]: u.get("industry") for u in live}, {})
    entries = []
    for u in live:
        t, h = u["ticker"], H[u["ticker"]]
        try:
            q = Q.assess(t, Is[t], vals.get(t)) if t in Is else None
        except Exception:  # noqa: BLE001 - one company's failure must not stop the others
            q = None
        entries.append({"ticker": t, "name": t, "company_id": t, "country": u.get("country"), "sector": u.get("sector"), "currency": "USD",
                        "identified": t in D["ident"], "bars": B[t], "co": {"valuation": vals.get(t), "quality": q, "stock_v2": res.get(t)},
                        "stmts": bool(h), "nrev": len(fm.annual_values(h, "revenue")), "filing_dates": bool(h), "ifrs_currency": None})
    return C.rank_entries(entries, docs, D["tr_json"], asof, asof, with_betas=True)


def _ic(score: pd.Series, fwd: pd.Series) -> float | None:
    d = pd.concat([score, fwd], axis=1).dropna()
    if len(d) < 8:
        return None
    return float(d.iloc[:, 0].rank().corr(d.iloc[:, 1].rank()))


def _stats(ic: list, h: int) -> dict:
    x = np.array([v for v in ic if v is not None], float)
    if len(x) < 3:
        return {"n": int(len(x)), "mean_ic": float(x.mean()) if len(x) else None}
    nw = newey_west_t(x, lags=max(0, h - 1))
    t = nw.get("t")
    return {"n": int(len(x)), "mean_ic": round(float(x.mean()), 4), "hit": round(float((x > 0).mean()), 3),
            "nw_t": None if t is None else round(float(t), 2), "p_two_sided": None if t is None else round(_p(t), 3)}


def _p(t: float) -> float:
    """two-sided normal p-value for a Newey-West t (approximate; overlapping horizons leave few independent observations)"""
    return float(math.erfc(abs(t) / math.sqrt(2)))


def evaluate(panel: dict, research: dict, D: dict) -> dict:
    tr = D["tr"]
    idx = list(tr.index)
    per_month, ic = [], {m: {h: [] for h in HORIZONS} for m in ("research", "v1_partial", "v2")}
    spread = {m: [] for m in ("research", "v1_partial", "v2")}
    overlap, corr = [], []
    comp = {k: {h: [] for h in HORIZONS} for k in C.WEIGHTS}
    for t, R in sorted(research.items()):
        el = {r["ticker"]: r["score"] for r in R["rows"] if r.get("rank")}
        df = panel["frames"].get(t)
        i = idx.index(t)
        if len(el) < 15 or df is None:
            per_month.append({"date": t.date().isoformat(), "eligible": len(el), "evaluated": False})
            continue
        S = {"research": pd.Series(el), "v1_partial": df["v1"].reindex(list(el)), "v2": df["v2"].reindex(list(el))}
        fw = {h: (tr.iloc[i + h] / tr.iloc[i] - 1).reindex(list(el)) for h in HORIZONS if i + h < len(idx)}
        for m, s in S.items():
            for h, f in fw.items():
                ic[m][h].append(_ic(s, f))
            if 1 in fw:
                top = s.dropna().sort_values(ascending=False).index[:TOP_N]
                spread[m].append(float(fw[1][top].mean() - fw[1].mean()))
        for k in C.WEIGHTS:
            cs = pd.Series({r["ticker"]: (r.get("components") or {}).get(k) for r in R["rows"] if r.get("rank")}, dtype=float)
            for h, f in fw.items():
                comp[k][h].append(_ic(cs, f))
        a, b = S["research"].rank(), S["v1_partial"].rank()
        ok = a.index.intersection(b.dropna().index)
        corr.append(float(a[ok].corr(b[ok])) if len(ok) >= 8 else None)
        tr10 = set(S["research"].sort_values(ascending=False).index[:TOP_N])
        tp10 = set(S["v1_partial"].dropna().sort_values(ascending=False).index[:TOP_N])
        overlap.append(len(tr10 & tp10))
        per_month.append({"date": t.date().isoformat(), "eligible": len(el), "evaluated": True, "rank_corr_research_v1p": corr[-1],
                          "top10_overlap": overlap[-1], "research_top10": sorted(tr10), "fwd1_research_top10_minus_eligible": spread["research"][-1] if 1 in fw else None})
    out = {"ic": {m: {f"{h}m": _stats(ic[m][h], h) for h in HORIZONS} for m in ic},
           "component_ic_diagnostic": {k: {f"{h}m": _stats(comp[k][h], h) for h in HORIZONS} for k in comp},
           "top10_minus_eligible_1m": {m: {"n": len(v), "mean_monthly": round(float(np.mean(v)), 4) if v else None,
                                           "annualised": round(float(np.mean(v)) * 12, 4) if v else None,
                                           **({"nw_t": round(float(t), 2), "p_two_sided": round(_p(t), 3)} if len(v) >= 3 and (t := newey_west_t(np.array(v)).get("t")) is not None else {})}
                                       for m, v in spread.items()},
           "agreement": {"mean_rank_corr_research_vs_v1_partial": round(float(np.nanmean([c for c in corr if c is not None])), 3) if any(c is not None for c in corr) else None,
                         "mean_top10_overlap": round(float(np.mean(overlap)), 2) if overlap else None},
           "months": per_month}
    return out


def run(docs: Path) -> dict:
    docs = Path(docs)
    D = dataset(docs)
    months = list(D["tr"].index)
    start = months[0] + pd.offsets.MonthEnd(12)               # >= 252 bars possible
    months = [m for m in months if m >= start]
    panel = SR.build_panel(D, start=start.date().isoformat())
    out = {"layer": "research", "authorizes_trades": False, "version": C.SCORE_VERSION, "method": __doc__.strip(),
           "universe": len(D["universe"]), "universe_type": "current-universe (survivorship-biased)", "costs": "none assumed",
           "price_archive": {"first": D["tr"].index[0].date().isoformat(), "last_month_end": D["tr"].index[-1].date().isoformat()},
           "comparators": {"v1_partial": "production stock-v1 formula without analyst and regime inputs (no dated history)",
                           "v2": "stock-v2 point-in-time (research)"}}
    last = months[-1].date().isoformat()                       # replay fidelity: last replayed month vs today's live ranking
    P, L = research_as_of(D, docs, last), C.rank(docs)
    p = pd.Series({x["ticker"]: x["score"] for x in P["rows"] if x.get("rank")})
    q = pd.Series({x["ticker"]: x["score"] for x in L["rows"] if x.get("rank")})
    ok = p.index.intersection(q.index)
    out["replay_fidelity"] = {"replay_date": last, "live_market_date": L["market_date"], "both_eligible": len(ok),
                              "spearman": round(float(p[ok].rank().corr(q[ok].rank())), 3) if len(ok) >= 8 else None,
                              "top10_overlap": len(set(p.sort_values().index[-TOP_N:]) & set(q.sort_values().index[-TOP_N:])),
                              "note": "differences: fiscal-year (replay) vs trailing-twelve-month (live) flows, archetype default vs provider beta"}
    R = {m: research_as_of(D, docs, m.date().isoformat()) for m in months}
    ev = evaluate(panel, R, D)
    out["window"] = {"first_evaluated_month": next((x["date"] for x in ev["months"] if x["evaluated"]), None),
                     "last_month_end": months[-1].date().isoformat()}
    out |= ev
    return out


def main(argv=None) -> int:
    import argparse
    from .history import clean, write_json_atomic
    ap = argparse.ArgumentParser(description="research layer: point-in-time validation of the research ranking")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    a = ap.parse_args(argv)
    r = run(a.docs)
    write_json_atomic(a.docs / "research/research_ranking_validation.json", clean(r))
    print(json.dumps({"window": r["window"], "ic": r["ic"], "top10": r["top10_minus_eligible_1m"], "agreement": r["agreement"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
