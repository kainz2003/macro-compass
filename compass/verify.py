"""Phase 2: fundamental verification and anomaly detection.

Two kinds of numbers are kept strictly apart:
  * reported (historical) metrics - market cap, shares, ROE, operating margin, debt/equity - which can
    be recalculated or checked against SEC Company Facts filings;
  * forward analyst estimates - forward EPS, forward P/E, consensus target - which no filing can verify.
    Forward P/E is only checked for arithmetic consistency with price / forward EPS.

Each metric gets one status:
  verified    independently recalculated / sourced and within tolerance
  unverified  provider value present and plausible, but no independent check was possible
  anomalous   fails a recalculation or independent check, or is implausible and unconfirmed
  missing     no provider value
"Anomalous" means "do not trust for scoring", not "proven wrong": the raw value is always preserved.
No value is invented: an excluded metric is passed to scoring as missing (its weight is
re-normalised away by the existing methodology), never replaced by a favourable default.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from . import config

FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A"}
TAGS = {
    "net_income": ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
                "RevenuesNetOfInterestExpense"],
    "operating_income": ["OperatingIncomeLoss"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
}
TOL_DAYS = 7                     # period-end matching tolerance (52/53-week fiscal calendars)
SCORED = ("forward_pe", "roe", "op_margin", "debt_to_equity", "analyst_target")


# ------------------------------------------------------------------ small helpers
def _num(x):
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _year_back(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:           # 29 Feb
        return d.replace(year=d.year - 1, day=28)


def _r(x, n=4):
    return None if x is None else round(x, n)


def agrees(a: float, b: float, abs_tol: float | None = None, rel_tol: float | None = None) -> tuple[bool, float, float | None]:
    """(within tolerance, absolute difference, relative difference vs b)."""
    diff = a - b
    rel = abs(diff) / abs(b) if b else None
    ok = (abs_tol is not None and abs(diff) <= abs_tol) or (rel_tol is not None and rel is not None and rel <= rel_tol)
    return ok, diff, rel


def _in_range(v: float, rng) -> bool:
    return rng[0] <= v <= rng[1]


# ------------------------------------------------------------------ SEC Company Facts parsing
def _unit_rows(tag_obj: dict) -> tuple[str | None, list]:
    units = tag_obj.get("units", {})
    if "USD" in units:
        return "USD", units["USD"]
    cur = [u for u in units if len(u) == 3 and u.isalpha() and u.isupper()]
    return (cur[0], units[cur[0]]) if len(cur) == 1 else (None, [])


def _dedupe(rows: list, key) -> list:
    best = {}
    for r in rows:
        k = key(r)
        if k not in best or r.get("filed", "") > best[k].get("filed", ""):
            best[k] = r
    return list(best.values())


def ttm_flow(rows: list) -> dict | None:
    """Trailing-twelve-month value of a duration fact (income-statement line).

    Uses latest fiscal year + current YTD - prior-year YTD when a later 10-Q exists and its
    comparative is filed; otherwise the latest fiscal year. Returns the exact period and filing.
    """
    rows = [r for r in rows if r.get("start") and r.get("end") and r.get("form") in FORMS
            and _num(r.get("val")) is not None]
    rows = _dedupe(rows, lambda r: (r["start"], r["end"]))
    dur = lambda r: (_d(r["end"]) - _d(r["start"])).days  # noqa: E731
    annual = [r for r in rows if 350 <= dur(r) <= 380]
    if not annual:
        return None
    a = max(annual, key=lambda r: (r["end"], r.get("filed", "")))
    ea, sa = _d(a["end"]), _d(a["start"])
    res = {"value": float(a["val"]), "start": a["start"], "end": a["end"], "filed": a.get("filed"),
           "form": a.get("form"), "method": "latest fiscal year"}
    later = [r for r in rows if _d(r["end"]) > ea and dur(r) < 350
             and abs((_d(r["start"]) - (ea + timedelta(days=1))).days) <= TOL_DAYS]
    if not later:
        return res
    c = max(later, key=lambda r: (r["end"], r.get("filed", "")))
    ec = _d(c["end"])
    prior = [r for r in rows if abs((_d(r["end"]) - _year_back(ec)).days) <= TOL_DAYS
             and abs((_d(r["start"]) - sa).days) <= TOL_DAYS]
    if not prior:
        res["method"] = "latest fiscal year (prior-year YTD comparative unavailable)"
        res["note"] = f"later YTD period to {c['end']} not used"
        return res
    p = max(prior, key=lambda r: r.get("filed", ""))
    return {"value": float(a["val"]) + float(c["val"]) - float(p["val"]),
            "start": (_d(p["end"]) + timedelta(days=1)).isoformat(), "end": c["end"],
            "filed": max(a.get("filed", ""), c.get("filed", ""), p.get("filed", "")), "form": c.get("form"),
            "method": "fiscal year + current YTD - prior-year YTD"}


def instant_at(rows: list, target: date) -> dict | None:
    """Balance-sheet (instant) fact closest to `target` within TOL_DAYS, latest filing wins."""
    rows = [r for r in rows if not r.get("start") and r.get("end") and r.get("form") in FORMS
            and _num(r.get("val")) is not None and abs((_d(r["end"]) - target).days) <= TOL_DAYS]
    if not rows:
        return None
    rows = _dedupe(rows, lambda r: r["end"])
    return min(rows, key=lambda r: (abs((_d(r["end"]) - target).days), r["end"]))


def best_flow(gaap: dict, item: str) -> dict | None:
    """Most recent TTM across the candidate tags (companies switch revenue tags over time)."""
    best = None
    for prio, tag in enumerate(TAGS[item]):
        if tag not in gaap:
            continue
        unit, rows = _unit_rows(gaap[tag])
        res = ttm_flow(rows)
        if not res:
            continue
        res.update(tag=tag, unit=unit)
        if best is None or res["end"] > best["end"]:
            best = res
    return best


def extract_sec_metrics(doc: dict) -> dict:
    """Reduce a Company Facts document to the figures needed for verification."""
    facts = doc.get("facts", {}) or {}
    gaap = facts.get("us-gaap")
    out = {"status": "not_eligible", "eligible": False, "entity": doc.get("entityName")}
    if not gaap:
        out["reason"] = ("IFRS filer: us-gaap facts not available" if "ifrs-full" in facts
                         else "no us-gaap facts")
        return out
    used = [t for ts in TAGS.values() for t in ts if t in gaap]
    if not any(r.get("form") in FORMS for t in used for rows in gaap[t].get("units", {}).values() for r in rows):
        out["reason"] = "no us-gaap income-statement or equity facts from 10-K/10-Q/20-F/40-F filings"
        return out
    out.update(status="ok", eligible=True)

    ni, rev, oi = best_flow(gaap, "net_income"), best_flow(gaap, "revenue"), best_flow(gaap, "operating_income")
    out.update(net_income=ni, revenue=rev, operating_income=oi)

    roe = {"value": None}
    if ni is None:
        roe["reason"] = "TTM net income unavailable"
    else:
        end = _d(ni["end"])
        begin = _year_back(end)
        for tag in TAGS["equity"]:
            if tag not in gaap:
                continue
            unit, rows = _unit_rows(gaap[tag])
            if unit != ni["unit"]:
                continue
            e1, e0 = instant_at(rows, end), instant_at(rows, begin)
            if e1 and e0:
                roe.update(equity_tag=tag, equity_begin=float(e0["val"]), equity_begin_date=e0["end"],
                           equity_end=float(e1["val"]), equity_end_date=e1["end"],
                           filed=max(ni.get("filed", ""), e1.get("filed", "")))
                break
        if "equity_tag" not in roe:
            roe["reason"] = "shareholders' equity at start and end of the TTM period unavailable"
        else:
            avg = (roe["equity_begin"] + roe["equity_end"]) / 2
            roe["avg_equity"] = avg
            if roe["equity_begin"] <= 0 or roe["equity_end"] <= 0:
                roe["reason"] = "non-positive shareholders' equity: ROE not meaningful"
            else:
                roe["value"] = ni["value"] / avg
        roe.update(period_start=ni["start"], period_end=ni["end"], form=ni.get("form"),
                   net_income_tag=ni["tag"], method=ni["method"], unit=ni["unit"])
        roe.setdefault("filed", ni.get("filed"))
    out["roe"] = roe

    om = {"value": None}
    if rev is None:
        om["reason"] = "TTM revenue unavailable"
    elif oi is None:
        om["reason"] = "TTM operating income not reported (common for banks, insurers and REITs)"
    elif (rev["unit"] != oi["unit"] or abs((_d(rev["end"]) - _d(oi["end"])).days) > TOL_DAYS
          or abs((_d(rev["start"]) - _d(oi["start"])).days) > TOL_DAYS):
        om["reason"] = (f"revenue ({rev['start']}..{rev['end']}) and operating income "
                        f"({oi['start']}..{oi['end']}) periods or units differ")
    elif rev["value"] <= 0:
        om["reason"] = "non-positive TTM revenue"
    else:
        om.update(value=oi["value"] / rev["value"])
    if rev and oi:
        om.update(period_start=oi["start"], period_end=oi["end"], filed=max(rev.get("filed", ""), oi.get("filed", "")),
                  form=oi.get("form"), revenue_tag=rev["tag"], operating_income_tag=oi["tag"], method=oi["method"])
    out["op_margin"] = om

    dei = (facts.get("dei") or {}).get("EntityCommonStockSharesOutstanding")
    rows = (dei or {}).get("units", {}).get("shares", [])
    rows = [r for r in rows if _num(r.get("val")) is not None and r.get("end")]
    if rows:
        last = max(_dedupe(rows, lambda r: r["end"]), key=lambda r: r["end"])
        out["shares_outstanding"] = {"value": float(last["val"]), "as_of": last["end"],
                                     "filed": last.get("filed"), "form": last.get("form")}
    return out


# ------------------------------------------------------------------ per-stock verification
KEEP_NONE = {"provider", "used_in_score"}


def _m(status, **kw):
    """Metric record; None-valued detail fields are dropped to keep data.json compact."""
    return {"status": status, **{k: (_r(v) if isinstance(v, float) else v) for k, v in kw.items()
                                 if v is not None or k in KEEP_NONE}}


def _check_reported(name, prov, sec_entry, sec_eligible, abs_tol, rel_tol, rng, cfg, flags, disc, missing):
    """Shared logic for ROE and operating margin. Returns (metric dict, value to score or None)."""
    sec_val = sec_entry.get("value") if sec_entry else None
    period = ({k: sec_entry.get(k) for k in ("period_start", "period_end", "filed", "form", "method")}
              if sec_entry else {})
    reason = (sec_entry or {}).get("reason")
    use_sec = cfg["on_discrepancy"] == "use_sec"
    if prov is None:
        missing.append(name)
        if use_sec and sec_val is not None:
            return _m("missing", provider=None, sec=sec_val, used_in_score=True, score_source="sec", **period), sec_val
        return _m("missing", provider=None, sec=sec_val, used_in_score=False, sec_reason=reason, **period), None
    if sec_val is not None:
        ok, diff, rel = agrees(prov, sec_val, abs_tol, rel_tol)
        if ok:
            if not _in_range(prov, rng):
                flags.append(f"{name}_extreme_but_verified")
            return _m("verified", provider=prov, sec=sec_val, diff=diff, used_in_score=True, **period), prov
        disc.append({"metric": name, "provider": _r(prov), "independent": _r(sec_val), "diff": _r(diff),
                     "source": "SEC Company Facts", **period})
        flags.append(f"{name}_disagrees_with_sec")
        val = sec_val if use_sec else None
        return _m("anomalous", provider=prov, sec=sec_val, diff=diff, used_in_score=val is not None,
                  score_source="sec" if use_sec else None, **period), val
    if sec_eligible and reason and "non-positive" in reason:
        flags.append(f"{name}_with_non_positive_equity" if name == "roe" else f"{name}_{reason[:30]}")
        disc.append({"metric": name, "provider": _r(prov), "independent": None, "note": reason, **period})
        return _m("anomalous", provider=prov, sec=None, sec_reason=reason, used_in_score=False, **period), None
    if not _in_range(prov, rng):
        flags.append(f"{name}_implausible_unverified")
        return _m("anomalous", provider=prov, sec=None, sec_reason=reason, used_in_score=False,
                  note=f"outside plausible range {rng} and not confirmed by filings"), None
    return _m("unverified", provider=prov, sec=None, sec_reason=reason or "no SEC check available",
              used_in_score=True), prov


def verify_stock(ticker: str, rec: dict | None, sec: dict | None = None, last_close: float | None = None,
                 retrieved_at: str | None = None, cfg: dict | None = None) -> tuple[dict, dict]:
    """Returns (report, record-for-scoring). The scoring record is a copy of the provider record with
    anomalous / unreliable inputs set to None, so scoring treats them as missing rather than favourable."""
    cfg = {**config.VERIFICATION, **(cfg or {})}
    rng = cfg["plausible"]
    rec = rec or {}
    sec = sec or {}
    g = lambda k: _r(_num(rec.get(k)))  # noqa: E731
    raw = {"price": g("currentPrice"), "last_close": _r(_num(last_close)), "shares_outstanding": g("sharesOutstanding"),
           "market_cap": g("marketCap"), "forward_eps": g("forwardEps"), "forward_pe": g("forwardPE"),
           "roe": g("returnOnEquity"), "op_margin": g("operatingMargins"), "debt_to_equity": g("debtToEquity"),
           "target_price": g("targetMeanPrice"), "analyst_count": g("numberOfAnalystOpinions"),
           "recommendation_mean": g("recommendationMean"), "currency": rec.get("currency"),
           "financial_currency": rec.get("financialCurrency"), "retrieved_at": retrieved_at}
    sec_info = {"cik": sec.get("cik"), "eligible": bool(sec.get("eligible")), "status": sec.get("status", "not_run"),
                "reason": sec.get("reason"), "entity": sec.get("entity"), "retrieved_at": sec.get("retrieved_at")}
    from .sources import is_valid_fundamental
    if not is_valid_fundamental(rec):
        report = {"status": "missing", "raw": raw, "sec": sec_info, "reported": {}, "estimates": {},
                  "flags": ["fundamentals_unavailable"], "discrepancies": [],
                  "missing": ["fundamentals"], "excluded_from_score": [],
                  "provisional_reasons": ["provider fundamentals unavailable"]}
        return report, dict(rec)

    flags, disc, missing, excluded = [], [], [], []
    out = dict(rec)
    price, price_basis = raw["price"], "provider current price"
    if price is None and raw["last_close"] is not None:
        price, price_basis = raw["last_close"], "last daily close"
        flags.append("price_from_last_close")
    if raw["price"] is not None and raw["last_close"]:
        ok, _, rel = agrees(raw["price"], raw["last_close"], rel_tol=cfg["price_rel_tol"])
        if not ok:
            flags.append("price_disagrees_with_last_close")
            disc.append({"metric": "price", "provider": raw["price"], "independent": raw["last_close"],
                         "rel_diff": _r(rel), "source": "daily close series"})
    cur_mismatch = bool(raw["currency"] and raw["financial_currency"] and raw["currency"] != raw["financial_currency"])
    if cur_mismatch:
        flags.append("quote_and_reporting_currency_differ")

    # ---- reported: shares outstanding (vs SEC cover page) and market cap (vs price x shares)
    sh, mc = raw["shares_outstanding"], raw["market_cap"]
    sec_sh = (sec.get("shares_outstanding") or {})
    if sh is None:
        missing.append("shares_outstanding")
        m_sh = _m("missing", provider=None, sec=_num(sec_sh.get("value")))
    elif _num(sec_sh.get("value")):
        ok, diff, rel = agrees(sh, sec_sh["value"], rel_tol=cfg["shares_rel_tol"])
        m_sh = _m("verified" if ok else "anomalous", provider=sh, sec=sec_sh["value"], rel_diff=rel,
                  sec_as_of=sec_sh.get("as_of"), filed=sec_sh.get("filed"))
        if not ok:
            flags.append("shares_disagree_with_sec")
            disc.append({"metric": "shares_outstanding", "provider": sh, "independent": sec_sh["value"],
                         "rel_diff": _r(rel), "source": "SEC dei:EntityCommonStockSharesOutstanding",
                         "note": "may reflect share classes, ADR ratio or buybacks since the cover date"})
    else:
        m_sh = _m("unverified", provider=sh, sec=None)
    if mc is None:
        missing.append("market_cap")
        m_mc = _m("missing", provider=None, recomputed=(price * sh) if (price and sh) else None)
    elif price is None or sh is None:
        flags.append("market_cap_not_recomputable")
        m_mc = _m("unverified", provider=mc, recomputed=None, note="price or shares outstanding missing")
    else:
        rec_mc = price * sh
        ok, diff, rel = agrees(mc, rec_mc, rel_tol=cfg["mcap_rel_tol"])
        m_mc = _m("verified" if ok else "anomalous", provider=mc, recomputed=rec_mc, rel_diff=rel,
                  basis=f"{price_basis} x shares outstanding")
        if not ok:
            flags.append("market_cap_mismatch")
            disc.append({"metric": "market_cap", "provider": mc, "independent": _r(rec_mc, 0), "rel_diff": _r(rel),
                         "source": "price x shares outstanding",
                         "note": "may reflect multiple share classes or ADR ratio; display only, not scored"})

    # ---- reported: ROE and operating margin (vs SEC TTM), debt/equity (plausibility only)
    m_roe, roe_use = _check_reported("roe", raw["roe"], sec.get("roe"), sec_info["eligible"], cfg["roe_abs_tol"],
                                     cfg["roe_rel_tol"], rng["roe"], cfg, flags, disc, missing)
    if m_roe.get("sec") is not None and isinstance(sec.get("roe"), dict):
        m_roe.update({k: _r(_num(sec["roe"].get(k)), 0) for k in ("equity_begin", "equity_end")})
        m_roe.update(net_income_ttm=_r(_num((sec.get("net_income") or {}).get("value")), 0))
    m_om, om_use = _check_reported("op_margin", raw["op_margin"], sec.get("op_margin"), sec_info["eligible"],
                                   cfg["margin_abs_tol"], cfg["margin_rel_tol"], rng["op_margin"], cfg,
                                   flags, disc, missing)
    if m_om.get("sec") is not None:
        m_om.update(revenue_ttm=_r(_num((sec.get("revenue") or {}).get("value")), 0),
                    operating_income_ttm=_r(_num((sec.get("operating_income") or {}).get("value")), 0))
    de = raw["debt_to_equity"]
    eq_end = _num((sec.get("roe") or {}).get("equity_end"))
    if de is None:
        missing.append("debt_to_equity")
        m_de, de_use = _m("missing", provider=None, used_in_score=False), None
    elif de < 0 or (eq_end is not None and eq_end <= 0):
        flags.append("debt_to_equity_with_negative_equity")
        m_de, de_use = _m("anomalous", provider=de, used_in_score=False,
                          note="negative shareholders' equity: D/E not meaningful"), None
    elif not _in_range(de, rng["debt_to_equity"]):
        flags.append("debt_to_equity_implausible_unverified")
        m_de, de_use = _m("anomalous", provider=de, used_in_score=False,
                          note=f"outside plausible range {rng['debt_to_equity']}"), None
    else:
        m_de, de_use = _m("unverified", provider=de, used_in_score=True), de

    # ---- estimates: forward EPS / P/E (arithmetic consistency only)
    eps, fpe = raw["forward_eps"], raw["forward_pe"]
    m_eps = _m("unverified" if eps is not None else "missing", provider=eps)
    fpe_use = fpe
    if eps is None:
        missing.append("forward_eps")
    if fpe is None and eps is None:
        missing.append("forward_pe")
        m_fpe = _m("missing", provider=None, recomputed=None)
    elif eps is None:
        flags.append("forward_pe_not_recomputable_missing_eps")
        m_fpe = _m("unverified", provider=fpe, recomputed=None, note="forward EPS missing")
        if fpe > 0 and not _in_range(fpe, rng["forward_pe"]):
            flags.append("forward_pe_implausible_unverified")
            m_fpe["status"], fpe_use = "anomalous", None
    elif eps <= 0:
        flags.append("non_positive_forward_eps")
        recomputed = price / eps if (price and eps < 0) else None
        if fpe is not None and fpe > 0:
            disc.append({"metric": "forward_pe", "provider": _r(fpe), "independent": _r(recomputed),
                         "source": "price / forward EPS", "note": "positive P/E reported with non-positive EPS"})
            m_fpe = _m("anomalous", provider=fpe, recomputed=recomputed, note="EPS estimate is not positive")
        elif fpe is None:
            missing.append("forward_pe")
            m_fpe = _m("missing", provider=None, recomputed=recomputed, note="loss expected: P/E not meaningful")
        else:
            m_fpe = _m("unverified", provider=fpe, recomputed=recomputed, note="loss expected: P/E not meaningful")
        # Loss-makers keep the existing "negative P/E ranks cheapest-last" treatment; never a positive multiple.
        fpe_use = recomputed
    elif price is None:
        m_fpe = _m("unverified" if fpe is not None else "missing", provider=fpe, recomputed=None,
                   note="price missing")
    else:
        recomputed = price / eps
        if fpe is None:
            missing.append("forward_pe")
            m_fpe, fpe_use = _m("missing", provider=None, recomputed=recomputed), None
        elif cur_mismatch:
            m_fpe = _m("unverified", provider=fpe, recomputed=recomputed,
                       note="quote and reporting currencies differ; EPS may be in reporting currency")
        else:
            ok, diff, rel = agrees(fpe, recomputed, rel_tol=cfg["fpe_rel_tol"])
            if ok:
                m_fpe = _m("verified", provider=fpe, recomputed=recomputed, rel_diff=rel)
                if not _in_range(fpe, rng["forward_pe"]):
                    flags.append("forward_pe_extreme")
            else:
                flags.append("forward_pe_mismatch")
                disc.append({"metric": "forward_pe", "provider": _r(fpe), "independent": _r(recomputed),
                             "rel_diff": _r(rel), "source": "price / forward EPS"})
                m_fpe, fpe_use = _m("anomalous", provider=fpe, recomputed=recomputed, rel_diff=rel), None
    m_fpe["used_in_score"] = fpe_use is not None

    # ---- estimates: consensus target (needs >= min_analysts estimates)
    n, tgt = raw["analyst_count"], raw["target_price"]
    upside = (tgt / price - 1) if (tgt is not None and tgt > 0 and price) else None
    reliable = True
    note = None
    count_ok = n is not None and n >= cfg["min_analysts"]
    if n is None:
        flags.append("missing_analyst_count")
        reliable, note = False, "analyst count unavailable"
    elif n < cfg["min_analysts"]:
        flags.append("low_analyst_count")
        reliable, note = False, f"{int(n)} estimates < minimum {cfg['min_analysts']}"
    if tgt is None:
        missing.append("target_price")
        status, reliable = "missing", False
    elif tgt <= 0 or price is None or not _in_range(upside, rng["upside"]):
        status, reliable = "anomalous", False
        flags.append("anomalous_analyst_target")
        disc.append({"metric": "analyst_target", "provider": _r(tgt), "independent": _r(price),
                     "implied_upside": _r(upside), "source": "current price",
                     "note": f"implied upside outside plausible range {rng['upside']}"})
    else:
        status = "unverified"
    m_tgt = _m(status, target=tgt, upside=upside, analyst_count=n, reliable=reliable,
               recommendation_used=count_ok and raw["recommendation_mean"] is not None,
               used_in_score=reliable, note=note,
               retrieved_at=retrieved_at)

    # ---- scoring record: excluded inputs become missing, never favourable
    out["forwardPE"], out["returnOnEquity"], out["operatingMargins"], out["debtToEquity"] = fpe_use, roe_use, om_use, de_use
    if not reliable:
        out["targetMeanPrice"] = None
    if not count_ok:             # recommendation mean is consensus too: same coverage requirement
        out["recommendationMean"] = None
    if raw["price"] is None and price is not None:
        out["currentPrice"] = None   # scoring falls back to the last close itself
    reported = {"market_cap": m_mc, "shares_outstanding": m_sh, "roe": m_roe, "op_margin": m_om, "debt_to_equity": m_de}
    estimates = {"forward_eps": m_eps, "forward_pe": m_fpe, "analyst_target": m_tgt}
    every = {**reported, **estimates}
    for k in SCORED:
        if every[k]["status"] != "missing" and not every[k].get("used_in_score"):
            excluded.append(k)
    reasons = []
    for k in excluded:
        note = every[k].get("note") if k == "analyst_target" and every[k]["status"] != "anomalous" else None
        reasons.append(f"{k} excluded from score: {every[k]['status']}" + (f" ({note})" if note else ""))
    statuses = [v["status"] for k, v in every.items() if k != "forward_eps"]
    if "anomalous" in statuses:
        overall = "anomalous"
    elif any(s == "verified" for s in statuses):
        overall = "partial" if any(s in ("unverified", "missing") for s in statuses) else "verified"
    elif all(s == "missing" for s in statuses):
        overall = "missing"
    else:
        overall = "unverified"
    sec_info["stale_filing"] = False
    pe = (sec.get("roe") or {}).get("period_end") or (sec.get("op_margin") or {}).get("period_end")
    if pe:
        sec_info["latest_period_end"] = pe
    report = {"status": overall, "raw": raw, "sec": sec_info, "reported": reported, "estimates": estimates,
              "flags": sorted(set(flags)), "discrepancies": disc, "missing": sorted(set(missing)),
              "excluded_from_score": excluded, "provisional_reasons": reasons}
    return report, out


# ------------------------------------------------------------------ whole universe
def verify_all(fund: dict, tickers: list[str], sec_results: dict | None, last_close: dict,
               retrieved: dict, asof: date, cfg: dict | None = None) -> tuple[dict, dict, dict]:
    """Returns (reports by ticker, fundamentals-for-scoring, summary)."""
    cfg = {**config.VERIFICATION, **(cfg or {})}
    reports, scoring_fund = {}, {}
    for t in tickers:
        sec = (sec_results or {}).get(t)
        rep, rec = verify_stock(t, fund.get(t), sec, last_close.get(t), retrieved.get(t), cfg)
        pe = rep["sec"].get("latest_period_end")
        if pe and (asof - _d(pe)).days > cfg["sec_max_age_days"]:
            rep["sec"]["stale_filing"] = True
            rep["flags"] = sorted(set(rep["flags"]) | {"stale_sec_filing"})
        reports[t] = rep
        if t in fund:
            scoring_fund[t] = rec
    counts: dict = {}
    for rep in reports.values():
        for grp in ("reported", "estimates"):
            for k, m in rep[grp].items():
                counts.setdefault(k, {}).setdefault(m["status"], 0)
                counts[k][m["status"]] += 1
    summary = {"stocks": len(reports),
               "by_status": {s: sum(1 for r in reports.values() if r["status"] == s)
                             for s in ("verified", "partial", "unverified", "anomalous", "missing")},
               "metric_status_counts": counts,
               "with_discrepancies": sorted(t for t, r in reports.items() if r["discrepancies"]),
               "excluded_inputs": {t: r["excluded_from_score"] for t, r in reports.items() if r["excluded_from_score"]}}
    return reports, scoring_fund, summary


def sec_source_report(sec_results: dict | None, tickers: list[str], asof: date, fetch_meta: dict | None = None,
                      cfg: dict | None = None) -> dict:
    """Coverage/freshness of SEC Company Facts, with eligible filers as the denominator."""
    cfg = {**config.VERIFICATION, **(cfg or {})}
    fm = fetch_meta or {}
    base = {"label": "SEC Company Facts (XBRL)", "attempted_at": fm.get("attempted_at"),
            "retrieved_at": fm.get("retrieved_at") if sec_results else None, "requested": len(tickers)}
    if not sec_results:
        return {**base, "status": "not_run", "eligible": 0, "valid": 0, "coverage_pct": None, "missing": [],
                "not_eligible": {}, "failed": [], "latest_filing": None,
                "reason": fm.get("reason") or "SEC verification not run (demo, skipped fundamentals or fetch failure)",
                "freshness": {"status": "unknown", "basis": "reporting period end"}}
    eligible = [t for t in tickers if (sec_results.get(t) or {}).get("eligible")]
    not_el = {t: (sec_results.get(t) or {}).get("reason") or "not fetched" for t in tickers if t not in eligible}
    failed = sorted(t for t in tickers if (sec_results.get(t) or {}).get("status") in ("fetch_failed", "parse_failed"))
    valid = [t for t in eligible if (sec_results[t].get("roe") or {}).get("value") is not None
             or (sec_results[t].get("op_margin") or {}).get("value") is not None]
    periods, filed, stale = {}, [], []
    for t in eligible:
        r = sec_results[t]
        pe = (r.get("roe") or {}).get("period_end") or (r.get("op_margin") or {}).get("period_end")
        periods[t] = pe
        f = (r.get("roe") or {}).get("filed") or (r.get("op_margin") or {}).get("filed")
        if f:
            filed.append(f)
        if pe and (asof - _d(pe)).days > cfg["sec_max_age_days"]:
            stale.append(t)
    pct = round(100.0 * len(valid) / len(eligible), 1) if eligible else None
    fresh = "fresh" if eligible and not stale else ("stale" if stale else "unknown")
    return {**base, "status": "ok" if eligible and len(valid) == len(eligible) else ("partial" if valid else "failed"),
            "eligible": len(eligible), "valid": len(valid), "coverage_pct": pct,
            "missing": sorted(set(eligible) - set(valid)), "not_eligible": not_el, "failed": failed,
            "latest_filing": max(filed) if filed else None, "period_end_by_ticker": periods,
            "freshness": {"status": fresh, "basis": "reporting period end", "max_age_days": cfg["sec_max_age_days"],
                          "stale": sorted(stale)}}
