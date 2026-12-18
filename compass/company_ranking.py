"""RESEARCH LAYER: company investment-readiness ladder and research ranking (restored v4 selection-1.0.0 method).

ISOLATION (enforced by tests/test_company_ranking.py)
  This module is research only. It does not replace or modify the production ranking (docs/data.json stock scores,
  copied by compass/selection.py), it is never imported by the trading desk, the rules engine or the broker, and its
  output (docs/research/research_ranking.json, "layer": "research") cannot authorise a trade or change a production
  proposal. It deliberately does NOT write the production desk artifact (company_ranking.json in docs/research, written
  by selection.write_artifact and read by intel_pipeline). Production scores appear beside research scores only for comparison, each labelled with its layer.

INPUTS (unchanged production outputs; nothing is recomputed with a different model)
  docs/universe/security_master.json   identifiers and coverage flags
  docs/companies/<T>.json              production valuation (valuation-6b), quality and stock-v2 records
  docs/history/fundamentals.json       SEC filings with filing dates
  docs/market/prices/<T>.json          daily bars
  docs/transmission.json               macro transmission links and stress presets
  The v4 valuation-model upgrades (capex fade, margin reversion, peer growth) changed compass/valuation.py and are NOT
  restored: they would change production valuations. Values are re-priced with production valuation.value_per_share.
  Structured event overlays are not restored (no overlay registry exists in this release).

READINESS LADDER (every company gets exactly one level; the reason it stops is recorded)
  1 identified            in the security master
  2 listing verified      validated identifier (FIGI / CIK / ISIN) and a stored price history
  3 statements retrieved  financial statements actually retrieved (a ticker or CIK alone is not statements)
  4 history sufficient    >= 4 fiscal years of filed revenue
  5 valuation-ready       the production valuation model produced a value (status 'valued')
  6 backtest-ready        statements with filing dates and >= 3 years of prices
  7 investment-eligible   passes today's gates: quality and valuation confidence assessed and not low, >= 252 fresh
                          daily bars, 20-day traded value >= $10m, a positive base value at today's price, no failed data
                          verification, 12-1 month momentum >= -40%

SCORE (eligible companies only; cross-sectional percentiles 0-1; weights pre-registered in v4, unchanged, not tuned)
  valuation 0.40  CONVERGENCE: expected annual return if the price converged to the base value over 3 years (re-priced at
                  today's close), 50% across the eligible set and 50% within the archetype (>= 5 names)
  downside  0.10  bear-case convergence return     quality 0.20  filing-based quality score
  strength  0.05  balance-sheet strength           confidence 0.15  valuation confidence
  risk      0.10  1 - percentile of the worst macro stress loss (company factor betas x transmission presets; volatility
                  fallback when betas are unavailable)
  A missing component is dropped and the remaining weights re-normalised (stated per row).
  Convergence returns are a model assumption, not a forecast: the base values sit below market for most companies,
  so the ranking uses percentiles and absolute upside is shown only for context.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import valuation as V

LAYER = "research"
SCORE_VERSION = "research-ranking-1.0.0 (v4 selection-1.0.0 method)"
WEIGHTS = {"valuation": 0.40, "downside": 0.10, "quality": 0.20, "strength": 0.05, "confidence": 0.15, "risk": 0.10}
MIN_ADV, MIN_BARS, BACKTEST_BARS, STALE_DAYS, MOM_FLOOR = 10e6, 252, 756, 5, -0.40
LADDER = ["identified", "listing verified", "statements retrieved", "history sufficient", "valuation-ready", "backtest-ready",
          "investment-eligible"]
STRESS = ["recession", "credit_crisis", "rate_shock", "inflation_shock", "oil_shock", "dollar_up", "china_slowdown"]
DISCLAIMER = ("Research layer only: this ranking does not drive recommendations, proposals or orders. Production scores "
              "(stock-v1) come from docs/data.json and are unchanged.")


# ------------------------------------------------------------------ inputs
def load_prices(docs: Path, sym: str, asof: str | None = None) -> list:
    p = Path(docs) / "market/prices" / f"{sym.replace('/', '_')}.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text())
    return [b for b in d.get("bars", []) if b[4] is not None and (asof is None or b[0] <= asof)]


def _rets(bars: list, n: int = 252) -> dict:
    c = [(b[0], b[4]) for b in bars[-(n + 1):]]
    return {c[i][0]: math.log(c[i][1] / c[i - 1][1]) for i in range(1, len(c)) if c[i - 1][1] and c[i][1]}


def _adv(bars: list, n: int = 20) -> float | None:
    x = [b[4] * b[6] for b in bars[-n:] if len(b) > 6 and b[6]]   # [date, open, high, low, close, adj close, volume]
    return float(np.median(x)) if len(x) >= 10 else None


def factor_betas(docs: Path, bars: list) -> dict | None:
    """company betas on the transmission factor proxies (monthly log returns, <= 60 months, >= 36). Only months present in
    `bars` are used, so a date-truncated price history gives point-in-time betas (factor proxies are unrevised prices)."""
    try:
        from .transmission import _monthly_factor_returns
        import pandas as pd
    except Exception:  # noqa: BLE001
        return None
    key = str(docs)
    if getattr(factor_betas, "_docs", None) != key:
        factor_betas._F, factor_betas._docs = _monthly_factor_returns(docs), key
    F = factor_betas._F
    if F is None or F.empty or len(bars) < 800:
        return None
    s = pd.Series({pd.Timestamp(b[0]): b[4] for b in bars}).resample("ME").last()
    y = np.log(s).diff().rename("y")
    cols = [c for c in ("market", "rates", "credit", "oil", "usd", "inflation", "growth") if c in F]
    Fm = F.copy()
    Fm.index = pd.to_datetime(Fm.index).to_period("M").to_timestamp("M")
    y.index = y.index.to_period("M").to_timestamp("M")
    d = pd.concat([y, Fm[cols]], axis=1).dropna().iloc[-60:]
    if len(d) < 36:
        return None
    X = np.column_stack([np.ones(len(d)), d[cols].to_numpy()])
    b, *_ = np.linalg.lstsq(X, d["y"].to_numpy(), rcond=None)
    return {"betas": {c: float(b[i + 1]) for i, c in enumerate(cols)}, "months": len(d), "source": "historical (company monthly returns on factor proxies)"}


def stress_losses(betas: dict | None, tr: dict) -> dict:
    """return under each transmission preset: sum_f beta_f x factor-proxy shock (point estimate)"""
    if not betas or not tr.get("links"):
        return {}
    from .transmission import propagate
    out = {}
    for k in STRESS:
        sh = (tr.get("presets") or {}).get(k)
        if sh:
            out[k] = float(sum(betas["betas"].get(x, 0.0) * v[0] for x, v in propagate(tr["links"], sh).items()))
    return out


def reprice(v: dict, price: float | None) -> dict | None:
    """base / bear / bull values from the stored production inputs (production valuation.value_per_share) and the
    convergence (expected annual) returns at `price`"""
    if (v or {}).get("status") != "valued" or not price:
        return None
    q, sc = v.get("inputs_js"), dict(v.get("scenarios") or {})
    if q and q.get("kind") == "dcf":
        base0, base = sc.get("base"), V.value_per_share(q)
        if base and base0:
            k = base / base0                       # stored scenarios move with the base (same model, same date)
            sc = {s: (x * k if x else x) for s, x in sc.items()}
            sc["base"] = base
    if not sc.get("base") or sc["base"] <= 0:
        return None
    dy = (v.get("expected_returns") or {}).get("dividend_yield") or 0.0
    er = {s: ((x / price) ** (1 / V.HORIZON_YEARS) - 1 + dy) if x and x > 0 else -1.0 for s, x in sc.items()}
    return {"values": sc, "expected_annual": er, "upside": sc["base"] / price - 1, "margin_of_safety": 1 - price / sc["base"], "dividend_yield": dy}


def _pct(vals: dict) -> dict:
    ks = [k for k, x in vals.items() if x is not None and math.isfinite(x)]
    if len(ks) < 2:
        return {k: 0.5 for k in ks}
    order = sorted(ks, key=lambda k: vals[k])
    return {k: i / (len(order) - 1) for i, k in enumerate(order)}


# ------------------------------------------------------------------ ranking core (shared by live and point-in-time)
def rank_entries(entries: list[dict], docs: Path, tr: dict, D: str | None, today: str | None = None, with_betas: bool = True) -> dict:
    """entries: [{ticker, name, company_id, country, exchange, currency, sector, identified(bool), bars, co (company record
    or None), stmts(bool), nrev(int), filing_dates(bool), ifrs_currency(str|None)}]

    AS CODED IN v4 (kept, not changed): every company at level >= 5 is tested against the eligibility gates and becomes
    level 7 if it passes, so a company stopped at level 5 by the 3-year price requirement of level 6 can still be
    eligible. Today every valued company passes level 6, so the live ranking is unaffected; historically it means the
    level-6 price requirement does not bind (stated in the validation output)."""
    rows, ladder_counts = [], {k: 0 for k in LADDER}
    for e in entries:
        bars, co = e["bars"], e.get("co")
        v, q = (co or {}).get("valuation") or {}, (co or {}).get("quality") or {}
        conf = v.get("confidence") or {}
        steps = [True, bool(e["identified"] and bars), e["stmts"], e["nrev"] >= 4, v.get("status") == "valued",
                 e["filing_dates"] and len(bars) >= BACKTEST_BARS]
        why_stop = ["", "no validated identifier or no stored price history", "no financial statements retrieved (a ticker / CIK is not statements)",
                    f"only {e['nrev']} fiscal years of filed revenue (needs 4)",
                    (f"IFRS statements archived in {e['ifrs_currency']}: not valued (reporting-currency and ADR-ratio conversion not available)"
                     if e.get("ifrs_currency") else "valuation not produced: " + str(v.get("reason") or "no valuation inputs")[:140]),
                    "no point-in-time filing dates or < 3 years of prices"]
        level, stop = 0, None
        for i, ok in enumerate(steps):
            if not ok:
                stop = why_stop[i]
                break
            level = i + 1
        row = {k: e.get(k) for k in ("ticker", "name", "company_id", "country", "exchange", "currency", "sector")}
        row.update(level=level, stops_at=stop)
        price = bars[-1][4] if bars else None
        if co and level >= 5:
            rp = reprice(v, price)
            age = int((np.datetime64(today or D) - np.datetime64(bars[-1][0])).astype(int)) if bars and (today or D) else 99
            adv = _adv(bars)
            gates = []
            if conf.get("label") == "low":
                gates.append("valuation confidence low")
            if q.get("label") == "low":
                gates.append("quality low")
            if q.get("overall") is None or conf.get("score") is None:
                gates.append("quality or valuation confidence not assessed (a score would rest on missing data)")
            if len(bars) < MIN_BARS:
                gates.append(f"{len(bars)} daily bars (< {MIN_BARS})")
            if age > STALE_DAYS:
                gates.append(f"price stale ({bars[-1][0]})")
            if not adv or adv < MIN_ADV:
                gates.append(f"20-day traded value {('$%.1fm' % (adv / 1e6)) if adv else 'unknown'} below ${MIN_ADV / 1e6:.0f}m")
            if rp is None:
                gates.append("no positive base value at today's price")
            if ((co.get("stock_v2") or {}).get("data_state") or {}).get("state") == "anomalous":
                gates.append("financial data failed verification")
            rets = _rets(bars)
            vol = float(np.std(list(rets.values())) * math.sqrt(252)) if len(rets) > 60 else None
            mom = bars[-22][4] / bars[-253][4] - 1 if len(bars) >= 253 else None
            if mom is not None and mom < MOM_FLOOR:
                gates.append(f"12-1 month price momentum {mom:.0%} (< -40%: falling-knife rule)")
            fb = factor_betas(docs, bars) if with_betas else None
            st = stress_losses(fb, tr)
            row.update(price=price, price_date=bars[-1][0], archetype=v.get("archetype") or (co.get("stock_v2") or {}).get("archetype"),
                       method=v.get("method"), valuation_date=v.get("valuation_date"), value=rp and rp["values"]["base"], bear=rp and rp["values"].get("bear"),
                       bull=rp and rp["values"].get("bull"), upside=rp and rp["upside"], margin_of_safety=rp and rp["margin_of_safety"],
                       er_base=rp and rp["expected_annual"].get("base"), er_bear=rp and rp["expected_annual"].get("bear"),
                       quality=q.get("overall"), strength=(q.get("dimensions") or {}).get("balance-sheet strength"), confidence=conf.get("score"),
                       confidence_label=conf.get("label"), vol=vol, adv=adv, momentum_12_1=mom, betas=fb and fb["betas"], stress=st,
                       worst_stress=min(st.values()) if st else None, implied=(v.get("market_implied") or {}).get("reading"), gates=gates)
            if not gates:
                level = row["level"] = 7
                row["stops_at"] = None
            else:
                row["stops_at"] = "not eligible today: " + "; ".join(gates)
        ladder_counts[LADDER[level - 1]] += 1
        rows.append(row)
    el = [r for r in rows if r["level"] == 7]
    if el:
        g = _pct({r["ticker"]: r["er_base"] for r in el})
        arch: dict = {}
        for r in el:
            arch.setdefault(r["archetype"], []).append(r)
        ga = {}
        for rs in arch.values():
            ga.update(_pct({r["ticker"]: r["er_base"] for r in rs}) if len(rs) >= 5 else {r["ticker"]: g[r["ticker"]] for r in rs})
        comp = {"valuation": {t: 0.5 * g[t] + 0.5 * ga[t] for t in g}, "downside": _pct({r["ticker"]: r["er_bear"] for r in el}),
                "quality": {r["ticker"]: r["quality"] for r in el}, "strength": {r["ticker"]: r["strength"] for r in el},
                "confidence": {r["ticker"]: r["confidence"] for r in el},
                "risk": {t: 1 - p for t, p in _pct({r["ticker"]: -(r["worst_stress"] if r["worst_stress"] is not None else (r["vol"] or 0.3) * -0.5) for r in el}).items()}}
        for r in el:
            parts, wsum = {}, 0.0
            for k, w in WEIGHTS.items():
                x = comp[k].get(r["ticker"])
                if x is None:
                    continue
                parts[k] = round(float(x), 4)
                wsum += w
            r["score"] = round(sum(WEIGHTS[k] * x for k, x in parts.items()) / wsum, 4) if wsum else None
            r["components"] = parts
            r["missing_components"] = [k for k in WEIGHTS if k not in parts]
        el.sort(key=lambda r: (-(r["score"] or 0), r["ticker"]))
        for i, r in enumerate(el, 1):
            r["rank"] = i
    med = float(np.median([r["upside"] for r in el])) if el else None
    return {"layer": LAYER, "authorizes_trades": False, "disclaimer": DISCLAIMER, "generated": today or D, "market_date": D,
            "version": SCORE_VERSION, "weights": WEIGHTS, "method": __doc__.strip(), "ladder": LADDER, "ladder_counts": ladder_counts,
            "companies": len(rows), "eligible": len(el), "median_upside_eligible": med,
            "calibration_note": ("The production valuation model's base values sit below market prices for most companies (median upside "
                                 f"{med:+.0%} among eligible names), so the research ranking uses cross-sectional percentiles; absolute upside "
                                 "is shown but is not a forecast of returns.") if med is not None else None,
            "rows": rows}


# ------------------------------------------------------------------ live ranking from the published production outputs
def rank(docs: Path, today: str | None = None, with_betas: bool = True) -> dict:
    docs = Path(docs)
    rj = lambda p, d: json.loads((docs / p).read_text()) if (docs / p).exists() else d  # noqa: E731
    sm = rj("universe/security_master.json", {"securities": []})["securities"]
    fund = rj("history/fundamentals.json", {}).get("companies", {})
    tr = rj("transmission.json", {})
    cdir = docs / "companies"
    cos = {p.stem: json.loads(p.read_text()) for p in cdir.glob("*.json") if p.stem != "index"} if cdir.exists() else {}
    by_co: dict[str, dict] = {}
    for r in sm:                               # one row per company: the primary (or US) listing
        k = r.get("company_id") or r.get("security_id") or r["ticker"]
        cur = by_co.get(k)
        if cur is None or (r.get("country_listing") == "USA" and cur.get("country_listing") != "USA") or (r.get("primary_listing") and not cur.get("primary_listing")):
            by_co[k] = r
    for t in cos:                              # company files whose ticker is not in the master still count (stated)
        if not any(r["ticker"] == t and r.get("country_listing") in ("USA", None) for r in by_co.values()):
            by_co[f"CO:{t}"] = {"ticker": t, "name": t, "country_listing": "USA", "has_price": (docs / f"market/prices/{t}.json").exists(),
                                "statements_filed": t in fund, "note": "not in security master"}
    spy = load_prices(docs, "SPY")
    D = spy[-1][0] if spy else None
    entries = []
    for cid, r in by_co.items():
        us = r.get("country_listing") in ("USA", None)
        t = r["ticker"] if us else (r.get("yahoo") or r["ticker"])
        co = cos.get(r["ticker"]) if us else None
        flags = (r.get("coverage") or {}).get("flags") or {}
        bars = load_prices(docs, t) if (r.get("has_price") or co) else []
        f = fund.get(r["ticker"]) or {}
        entries.append({"ticker": t, "name": r.get("name"), "company_id": cid, "country": r.get("country_listing"), "exchange": r.get("exchange") or r.get("mic"),
                        "currency": r.get("trading_currency") or ("USD" if r.get("country_listing") == "USA" else None), "sector": r.get("sector"),
                        "identified": bool(r.get("figi") or r.get("cik") or r.get("isin")) or bool(co),
                        "co": co, "bars": bars,
                        "stmts": bool(flags.get("fundamentals") or r.get("statements_filed") or (co and (co.get("fundamentals") or {}).get("data_state", {}).get("state") == "current")),
                        "nrev": len(((f.get("history") or {}).get("revenue") or {}).get("obs") or {}),
                        "filing_dates": bool(r.get("statements_filed") or r["ticker"] in fund),
                        "ifrs_currency": f.get("currency") if f.get("taxonomy") == "ifrs-full" else None})
    out = rank_entries(entries, docs, tr, D, today, with_betas)
    prod = {s["ticker"]: s for s in rj("data.json", {}).get("stocks", [])}
    for r in out["rows"]:                     # production score beside the research score, for comparison only
        p = prod.get(r["ticker"])
        r["production"] = {"layer": "production", "model": "stock-v1", "score": p.get("score"), "rank": p.get("rank")} if p else None
    return out


def public_ranking(r: dict) -> dict:
    rows = sorted(r["rows"], key=lambda x: (-(x["level"]), x.get("rank") or 10 ** 6, x["ticker"]))
    return {k: v for k, v in r.items() if k != "rows"} | {"rows": rows}


def changes(prev: dict | None, cur: dict) -> list[dict]:
    """explainable ranking changes between two published rankings: entries, exits and moves of >= 5 places in the top 30"""
    if not prev:
        return []
    p = {x["ticker"]: x for x in prev.get("rows", []) if x.get("rank")}
    c = {x["ticker"]: x for x in cur.get("rows", []) if x.get("rank")}
    out = []
    for t, x in c.items():
        if x["rank"] > 30 and (t not in p or p[t]["rank"] > 30):
            continue
        if t not in p:
            out.append({"ticker": t, "change": "entered", "rank": x["rank"], "why": "became eligible"})
            continue
        d = p[t]["rank"] - x["rank"]
        if abs(d) >= 5:
            dc = {k: round(x["components"].get(k, 0) - p[t].get("components", {}).get(k, 0), 3) for k in x.get("components", {})}
            top = max(dc, key=lambda k: abs(dc[k]) * WEIGHTS[k]) if dc else None
            out.append({"ticker": t, "change": f"{'up' if d > 0 else 'down'} {abs(d)}", "rank": x["rank"], "from": p[t]["rank"],
                        "why": f"largest driver: {top} {dc[top]:+.2f}" if top else "", "component_changes": dc})
    for t, x in p.items():
        if t not in c and x["rank"] <= 30:
            row = next((r for r in cur.get("rows", []) if r["ticker"] == t), None)
            out.append({"ticker": t, "change": "left the eligible set", "from": x["rank"], "why": (row or {}).get("stops_at") or "not in the universe"})
    return sorted(out, key=lambda z: z.get("rank") or 999)


def main(argv=None) -> int:
    import argparse
    from .history import clean, read_json, write_json_atomic
    ap = argparse.ArgumentParser(description="research layer: write docs/research/research_ranking.json (never used for trading)")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    a = ap.parse_args(argv)
    pub = public_ranking(rank(a.docs))
    prev = read_json(a.docs / "research/research_ranking.json", None)
    pub["changes"] = changes(prev, pub) if prev and prev.get("market_date") != pub["market_date"] else (prev or {}).get("changes", [])
    write_json_atomic(a.docs / "research/research_ranking.json", clean(pub))
    print(json.dumps({"companies": pub["companies"], "eligible": pub["eligible"], "ladder": pub["ladder_counts"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
