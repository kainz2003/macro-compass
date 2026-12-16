"""Build docs/data.json for the Macro Compass dashboard.

    python build_data.py            # live: IMF, OECD (DBnomics fallback), FRED, Yahoo Finance
    python build_data.py --demo     # synthetic data, no network (UI and pipeline test)
    python build_data.py --skip-fundamentals   # faster live run (stocks scored without quality/value/analyst)
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from compass import allocation, backtest, config, explain, financials, geo, globaldata, governance, history, kpis, narrative, providers, quality, securities, segments, specialist, thesis, stockscore, valuation, portfolio, recommend, scoring, sources, verify
from compass.scoring import num

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("compass")
OUT = Path(__file__).parent / "docs" / "data.json"
HISTORY_DIR = Path(__file__).parent / "docs" / "history"


def price_tickers() -> list[str]:
    return sorted({c[3] for c in config.COUNTRIES} | {s[2] for s in config.SECTORS}
                  | {i[1] for i in config.INDUSTRIES} | {t for v in config.UNIVERSE.values() for t in v}
                  | set(config.EXTRA_PRICE_TICKERS))


def stock_tickers() -> list[str]:
    return sorted({t for v in config.UNIVERSE.values() for t in v})


def _timed(fetch_meta: dict, key: str, fn, *args, **kw):
    """Run a fetch, recording when it started and (only if it returned data) when it finished."""
    m = fetch_meta.setdefault(key, {})
    m["attempted_at"] = sources.utcnow()
    out = fn(*args, **kw)
    has = (len(out) > 0) if not isinstance(out, dict) or "data" not in out else bool(out["data"])
    m["retrieved_at"] = sources.utcnow() if has else None
    return out


def gather(demo: bool, skip_fund: bool):
    """Returns (imf, cli, fred, px, fund, fetch_meta)."""
    if demo:
        from tests.mock_data import mock_all
        now = sources.utcnow()
        from tests.mock_data import mock_geo
        imf, cli, fred, px, fund = mock_all()
        meta = {k: {"attempted_at": now, "retrieved_at": now}
                for k in ("imf", "oecd_cli", "fred", "prices", "fundamentals")}
        from tests.mock_data import mock_sector_weights
        meta["geo"] = {"attempted_at": now, "retrieved_at": now, "cache": mock_geo()}
        meta["sector_weights"] = {"attempted_at": now, "retrieved_at": now, "weights": mock_sector_weights()}
        from tests.mock_data import mock_sec_results       # synthetic financials for stock-v2 (no SEC request)
        meta["sec_financials"] = {t: r["financials"] for t, r in mock_sec_results(fund).items()}
        return imf, cli, fred, px, fund, meta
    from compass import fetchers as f
    meta: dict = {}
    imf = _timed(meta, "imf", f.fetch_imf)
    cli = _timed(meta, "oecd_cli", f.fetch_oecd_cli, start=config.HISTORY["cli_start"],
                 meta=meta.setdefault("oecd_cli", {}))
    fred = _timed(meta, "fred", f.fetch_fred, meta=meta.setdefault("fred", {}))
    px = _timed(meta, "prices", f.fetch_prices, price_tickers(), period=config.HISTORY["price_period"])
    if skip_fund:
        fund = {}
        meta["fundamentals"] = {"attempted_at": None, "retrieved_at": None, "skipped": True}
    else:
        fund = _timed(meta, "fundamentals", f.fetch_fundamentals, stock_tickers(),
                      meta=meta.setdefault("fundamentals", {}))
    # SEC Company Facts results ride along in fetch_meta so gather() keeps its 6-tuple shape.
    if config.SEC["enabled"] and not skip_fund:
        sec = _timed(meta, "sec", f.fetch_sec, stock_tickers(), meta=meta.setdefault("sec", {}))
        meta["sec"]["results"] = sec
    else:
        meta["sec"] = {"attempted_at": None, "retrieved_at": None, "results": None,
                       "reason": "disabled in config" if not config.SEC["enabled"] else "fundamentals skipped"}
    # Geographic revenue: cached per annual filing in docs/history/geo.json, refreshed incrementally.
    cache = history.read_json(HISTORY_DIR / "geo.json", {}).get("companies", {})
    ciks = {t: r["cik"] for t, r in (meta["sec"].get("results") or {}).items() if r.get("cik")}
    if ciks:
        cache = _timed(meta, "geo", f.fetch_geo, ciks, cache, datetime.now(timezone.utc).date().isoformat(),
                       meta=meta.setdefault("geo", {}))
    meta.setdefault("geo", {})["cache"] = cache
    sw = _timed(meta, "sector_weights", f.fetch_sector_weights, sorted({c[3] for c in config.COUNTRIES}))
    meta["sector_weights"]["weights"] = sw
    return imf, cli, fred, px, fund, meta


def records(df: pd.DataFrame, cols: list[str], index_name: str) -> list[dict]:
    out = []
    for idx, r in df.iterrows():
        d = {index_name: idx}
        for c in cols:
            v = r.get(c)
            d[c] = v if isinstance(v, (str, dict, list)) or v is None else num(v)
        out.append(d)
    return out


def main(argv=None):
    global HISTORY_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--skip-fundamentals", action="store_true")
    ap.add_argument("--year", type=int, default=None, help="forecast base year (default: current)")
    ap.add_argument("--out", type=Path, default=OUT, help="output path (default: docs/data.json)")
    ap.add_argument("--history-dir", type=Path, default=HISTORY_DIR, help="archive folder (default: docs/history)")
    ap.add_argument("--write-history", action="store_true", help="also archive demo builds (preview only)")
    a = ap.parse_args(argv)
    HISTORY_DIR = a.history_dir

    ctx: dict = {}
    try:
        data = build(a, ctx)
        sources.write_atomic(data, a.out)
    except sources.ValidationError as e:
        log.error("validation failed, keeping previous %s: %s", a.out, e.errors)
        return 1
    except Exception:  # noqa: BLE001 - any build failure must leave the last good file in place
        log.exception("build failed, keeping previous %s", a.out)
        return 1
    if ctx.get("companies"):                                # Phase 6A/6B detail: one lazily loaded file per company
        try:
            cdir = a.out.parent / "companies"
            cdir.mkdir(parents=True, exist_ok=True)
            idx = {}
            for t, c in ctx["companies"].items():
                history.write_json_atomic(cdir / f"{t}.json", history.clean(_compact(c)))
                v, f2 = c.get("valuation") or {}, c["stock_v2"]
                idx[t] = {"score_v2": f2.get("score"), "val_status": v.get("status"), "value_per_share": v.get("value_per_share"),
                          "upside": v.get("upside"), "method": v.get("method"), "confidence": (v.get("confidence") or {}).get("label"),
                          "expected_base": (v.get("expected_returns") or {}).get("base"), "quality": (c.get("quality") or {}).get("label"),
                          "quality_score": (c.get("quality") or {}).get("overall"), "stance": (c.get("thesis") or {}).get("stance")}
            history.write_json_atomic(cdir / "index.json", history.clean({"generated": data["meta"]["generated"], "companies": idx}))
            for k in ("industries", "coverage"):
                if ctx.get(k):
                    history.write_json_atomic(cdir / f"{k}.json", history.clean(_compact(ctx[k])))
        except Exception:  # noqa: BLE001
            log.exception("company files not written")
    # The private paper desk consumes this derived input. Keep it generated from
    # the same validated production output as the public dashboard; never recompute
    # scores here and never block the dashboard build if the desk artifact fails.
    try:
        from compass.selection import write_artifact
        write_artifact(a.out.parent)
    except Exception:  # noqa: BLE001
        log.exception("desk ranking artifact not written")
    m = data["meta"]
    log.info("wrote %s (%.0f KB) coverage=%s", a.out, a.out.stat().st_size / 1024, m["coverage"])
    for k, v in m["sources"].items():
        log.info("source %-12s %-8s %s/%s valid (%s%%) freshness=%s missing=%s", k, v["status"], v["valid"],
                 v["requested"], v["coverage_pct"], v["freshness"]["status"], v["missing"][:10])
    vs, sec = m["verification"]["summary"], m["verification"]["sec_source"]
    log.info("verification %s; provisional scores %d/%d; SEC %s: %s/%s eligible filers verified",
             vs["by_status"], vs["provisional"], vs["stocks"], sec["status"], sec["valid"], sec["eligible"])
    # Archive only what was validated and published; an archive failure never touches data.json.
    if not a.demo or a.write_history:
        try:
            st = history.archive(data, a.history_dir, ctx.get("px"), ctx.get("cli"), ctx.get("geo_cache"))
            log.info("history: %s (%d snapshots since %s)", st["snapshot"], st["count"], st["first"])
            if ctx.get("fundamentals"):
                history.archive_fundamentals(a.history_dir, ctx["fundamentals"], data["meta"]["generated"])
            rh = ctx.get("research_history")
            if rh:                                      # valuation vintages and research memory: only for validated, published builds
                d0 = data["meta"]["generated"][:10]
                valuation.record_history(a.history_dir / "valuation_history.json", rh["valuations"], d0)
                thesis.remember(a.history_dir / "research_memory.json", rh["theses"], d0)
            pst = governance.append_paper(data, a.history_dir / config.MODEL["paper"]["ledger"])
            log.info("paper ledger: %s", pst)
            if data.get("allocation"):
                rm = config.RESEARCH_MODEL
                rst = governance.append_paper(data, a.history_dir / rm["ledger"], data["allocation"]["portfolio"],
                                              f"{rm['id']}-research", rm["version"])
                log.info("research paper ledger: %s", rst)
        except Exception:  # noqa: BLE001
            log.exception("history archive failed; data.json was still updated")
        # Phase 4: strategy backtest (reconstructed + archived), written beside data.json
        try:
            bt = backtest.run_all(ctx["px"], ctx["cli"], ctx.get("fred"), ctx.get("sector_weights"), a.history_dir)
            bt["meta"]["generated"] = data["meta"]["generated"]
            bt["paper"] = governance.paper_track(ctx["px"], a.history_dir / config.MODEL["paper"]["ledger"])
            bt["paper_research"] = governance.paper_track(ctx["px"], a.history_dir / config.RESEARCH_MODEL["ledger"])
            sh = bt.pop("score_history", None)
            history.write_json_atomic(a.out.parent / "backtest.json", history.clean(bt))
            if sh:   # reconstructed month-end scores, separate so score charts need not load the backtest
                sh["generated"] = data["meta"]["generated"]
                history.write_json_atomic(a.out.parent / "score_history.json", history.clean(sh))
            log.info("backtest: %d signals, first trade %s, %d runs", bt["meta"]["signals"], bt["meta"]["first_trade"], len(bt["runs"]))
        except Exception:  # noqa: BLE001
            log.exception("backtest failed; data.json was still updated")
    return 0


def _stock_v2(data, fund, fund_scored, sec_results, demo_fin, vreports, ctx, history_dir):
    fins = {t: (r or {}).get("financials") for t, r in (sec_results or {}).items()}
    fins.update(demo_fin or {})
    archived = history.read_json(Path(history_dir) / "fundamentals.json", {}).get("companies", {})
    merged = {}
    for t in set(fins) | set(archived):                    # archived history survives a failed download
        f = fins.get(t) or {}
        old = (archived.get(t) or {}).get("history")
        if f.get("status") == "ok" or old:
            merged[t] = financials.merge_history(old, f.get("history") if f.get("status") == "ok" else None)
    if ctx is not None:
        ctx["fundamentals"] = {t: {"currency": (fins.get(t) or {}).get("currency") or (archived.get(t) or {}).get("currency"), "history": h}
                               for t, h in merged.items()}
    rows = [{"ticker": s["ticker"], "sector": s["sector"], "industry": s.get("industry")} for s in data["stocks"]]
    mom = {s["ticker"]: {"mom_12_1": s.get("mom_12_1"), "mom_6m": s.get("mom_6m")} for s in data["stocks"]}
    Is = {}
    res = stockscore.build_live(rows, fund, fund_scored, {t: {"financials": f} for t, f in fins.items()}, vreports, mom, merged,
                                data["meta"]["generated"][:10], inputs_out=Is)
    _phase6b(data, res, Is, rows, merged, fund, ctx, history_dir)
    for s in data["stocks"]:
        r = res.get(s["ticker"])
        if not r:
            continue
        s["score_v2"], s["rank_v2"] = r["score"], r.get("rank")
        s["archetype"], s["lifecycle"] = r["archetype"], r["lifecycle"]["label"]
        s["confidence_v2"] = r["confidence"]["label"]
        s["data_state_v2"] = r["data_state"]["state"]
        for f in config.STOCK_V2["factors"]:
            s[f"v2_{f}"] = (r["factors"].get(f) or {}).get("score")
    cov = {}
    for r in res.values():
        for m in r["metrics"]:
            c = cov.setdefault(m["id"], {"used_by": 0, "usable": 0})
            c["used_by"] += 1
            c["usable"] += int(m.get("status") in stockscore.USABLE and m.get("value") is not None)
    if ctx is not None:
        ctx["stock_v2"] = {t: r for t, r in res.items()}
    data["meta"]["stock_model"] = {"production": {"id": "stock-v1", "weights": config.STOCK_WEIGHTS, "note": "drives recommendations and portfolios"},
                                   "research": stockscore.model_info() | {"metric_coverage": cov,
                                                                          "financials_available": sum(1 for f in fins.values() if (f or {}).get("status") == "ok")}}


def _phase6b(data, res, Is, rows, merged, fund, ctx, history_dir):
    """Industry fundamentals, earnings quality and valuation per company (research; production untouched)."""
    if ctx is None:
        return
    try:
        sr = history.read_json(Path(history_dir).parent / "research" / "stock_research.json", None)
        kp = kpis.build_all(res, Is, rows, merged, kpis.research_summary(sr))
    except Exception:  # noqa: BLE001
        log.exception("industry fundamentals failed")
        kp = {}
    px, fred = ctx.get("px"), ctx.get("fred") or {}
    prices = {t: float(px[t].dropna().iloc[-1]) for t in res if px is not None and t in px and px[t].notna().any()}
    s10 = fred.get("DGS10") if isinstance(fred, dict) else None
    try:
        rf = float(s10.dropna().iloc[-1]) / 100 if s10 is not None and len(s10.dropna()) else None
    except Exception:  # noqa: BLE001
        rf = None
    try:
        vals = valuation.value_all(res, Is, prices, {"rf": rf, "date": data["meta"]["generated"][:10]},
                                   {r["ticker"]: r.get("industry") for r in rows}, {t: (fund.get(t) or {}).get("beta") for t in res})
    except Exception:  # noqa: BLE001
        log.exception("valuation failed")
        vals = {}
    for s in data["stocks"]:
        v = vals.get(s["ticker"]) or {}
        s["val_status"] = v.get("status")
        if v.get("status") == "valued":
            s["val_upside"], s["val_method"], s["val_conf"] = round(v["upside"], 4), v["method"], v["confidence"]["label"]
        eq = (kp.get(s["ticker"]) or {}).get("earnings_quality") or {}
        s["accruals"] = eq.get("accruals")
    qual = {}
    for t in res:
        if t in Is:
            try:
                qual[t] = quality.assess(t, Is[t], vals.get(t))
            except Exception:  # noqa: BLE001 - one company's failure must not stop the others
                log.exception("quality assessment failed for %s", t)
    ctx["companies"] = {t: {"ticker": t, "generated": data["meta"]["generated"], "stock_v2": res[t], "fundamentals": kp.get(t), "valuation": vals.get(t),
                            "quality": qual.get(t)} for t in res}
    try:                                                     # specialist frameworks and sum-of-the-parts (cross-checks)
        peers = valuation.peer_multiples(res)
        gcache = ctx.get("geo_cache") or {}
        for t, co in ctx["companies"].items():
            arch, I, v = res[t].get("archetype"), Is.get(t) or {}, vals.get(t) or {}
            coe = next((x["value"] for x in v.get("assumptions", []) if x.get("name") in ("cost of equity", "Cost of equity")), None)
            sp = specialist.analyse(arch, I, prices.get(t), coe)
            if sp:
                co["specialist"] = sp
            fil = geo.filing_as_of((gcache.get(t) or {}).get("filings", []), data["meta"]["generated"][:10])
            bus = (fil or {}).get("business")
            if bus:
                ins = I.get("inst") or {}
                d = (ins.get("debt_combined") or ins.get("debt_long_term") or 0) - (ins.get("cash") or 0)
                co["segments"] = bus
                co["sotp"] = segments.sotp(bus, arch, peers, d, ins.get("minority_interest"), ins.get("shares_outstanding"))
    except Exception:  # noqa: BLE001
        log.exception("specialist / SOTP analysis failed")
    try:
        scen = thesis.load_scenarios(Path(history_dir).parent)
        sect = {r["ticker"]: r.get("sector") for r in data["stocks"]}
        tctx = thesis.context(Path(history_dir).parent)
        th = {t: thesis.build(t, vals.get(t), qual.get(t), sect.get(t), scen, tctx) for t in ctx["companies"]}
        memo = thesis.remember(Path(history_dir) / "research_memory.json", th, data["meta"]["generated"][:10], write=False)   # read-only until validated
        ctx["research_history"] = {"valuations": vals, "theses": th}
        for t, co in ctx["companies"].items():
            co["thesis"], co["thesis_review"] = th.get(t), memo.get(t)
    except Exception:  # noqa: BLE001
        log.exception("theses / research memory not built")
    inds_by_etf = {r["etf"]: r for r in data.get("industries") or []}
    for s in data["stocks"]:
        co = ctx["companies"].get(s["ticker"])
        if co is not None:
            try:
                co["overview"] = narrative.company_narrative(s, co, inds_by_etf, data.get("regime") or {})
            except Exception:  # noqa: BLE001
                log.exception("overview failed for %s", s["ticker"])
    try:
        ctx["industries"] = _industry_pages(data["stocks"], ctx["companies"])
        master = securities.from_current_universe(data["stocks"], ctx.get("ciks"))
        ctx["coverage"] = globaldata.coverage(master, [{"ticker": t, "price": p} for t, p in prices.items()], ctx["companies"],
                                              providers.status(), data["meta"]["generated"][:10])
    except Exception:  # noqa: BLE001
        log.exception("industry pages / coverage not built")
    data["meta"]["valuation_model"] = {"id": "valuation-6b", "version": "0.1.0", "status": "research", "rf": rf,
                                       "valued": sum(1 for v in vals.values() if v.get("status") == "valued"), "companies": len(vals),
                                       "method": valuation.__doc__.split("METHOD SELECTION")[1].strip()[:1500],
                                       "kpi_catalogue": kpis.catalogue()}


def _industry_pages(stocks, companies) -> dict:
    """Per archetype: members, KPI medians/IQR from company values, trend tallies and the valuation distribution."""
    out = {}
    for s in stocks:
        c = companies.get(s["ticker"]) or {}
        f = c.get("fundamentals") or {}
        a = f.get("archetype")
        if not a:
            continue
        g = out.setdefault(a, {"archetype": a, "label": f.get("archetype_label"), "what_matters": f.get("what_matters"), "members": [],
                               "_k": {}, "_t": {}, "_u": [], "valued": 0, "not_valued": 0})
        v = c.get("valuation") or {}
        g["members"].append({"ticker": s["ticker"], "name": s.get("name"), "industry": s.get("industry"), "score_v2": (c.get("stock_v2") or {}).get("score"),
                             "upside": v.get("upside"), "method": v.get("method"), "val_status": v.get("status")})
        g["valued" if v.get("status") == "valued" else "not_valued"] += 1
        if v.get("upside") is not None:
            g["_u"].append(v["upside"])
        for k in f.get("kpis") or []:
            if k.get("value") is not None:
                g["_k"].setdefault(k["id"], {"label": k["label"], "unit": k["unit"], "v": []})["v"].append(k["value"])
        for tid, tr in (f.get("trends") or {}).items():
            st = (tr.get("y5") or {}).get("state")
            if st:
                g["_t"].setdefault(tid, {"label": tr["label"], "improving": 0, "stable": 0, "deteriorating": 0})[st] += 1
    for g in out.values():
        g["kpis"] = [{"id": k, "label": d["label"], "unit": d["unit"], "n": len(d["v"]), "median": float(pd.Series(d["v"]).median()),
                      "p25": float(pd.Series(d["v"]).quantile(.25)), "p75": float(pd.Series(d["v"]).quantile(.75))}
                     for k, d in g.pop("_k").items() if len(d["v"]) >= 3]
        g["trends_5y"] = list(g.pop("_t").values())
        u = g.pop("_u")
        g["valuation"] = {"n": len(u), "median_upside": float(pd.Series(u).median()) if u else None,
                          "share_above_value": float(sum(x < 0 for x in u) / len(u)) if u else None}
    return out


def _compact(o):
    """Drop empty fields and round floats (keeps the per-stock detail file small)."""
    if isinstance(o, dict):
        return {k: _compact(v) for k, v in o.items() if v is not None and v != [] and v != ""}
    if isinstance(o, list):
        return [_compact(v) for v in o]
    if isinstance(o, float):
        return o if (o != o or o in (float("inf"), float("-inf"))) else float(f"{o:.5g}")
    return o


def recommendations_and_portfolios(cdf, idf, px, stocks, regime, sector_weights=None):
    phase_cov = float(cdf.phase.notna().mean()) if len(cdf) else 0.0
    label = f"US {regime.get('us_phase')}" if regime.get("us_phase") else None
    recs = recommend.industry_recs(idf, stocks, phase_cov, regime.get("global_infl_dir", 0), label)
    opps = recommend.opportunities(cdf, idf, px, recs, stocks, sector_weights)
    top_opps = [o for o in opps if o["top10"]]
    cands = {"industry": [{**r, "proxy": r["etf"], "id": r["etf"], "label": r["name"]} for r in recs[:10]],
             "geo": top_opps}
    pfs = {}
    for u in config.BACKTEST["grid"]["universe"]:
        for n in config.BACKTEST["grid"]["top"]:
            for m in config.BACKTEST["grid"]["weighting"]:
                pfs[f"{u}-{n}-{m}"] = portfolio.build(cands[u][:n], n, m)
    rec = {"industries": recs, "opportunities": top_opps + [o for o in opps if not o["top10"]][:20],
           "opportunity_universe": len(opps), "method": recommend.__doc__.strip()}
    pf = {"portfolios": pfs, "default": "geo-10-conviction", "rules": portfolio.__doc__.strip(),
          "limits": config.PORTFOLIO, "min_score": config.RECOMMEND["min_score"]}
    return rec, pf


def build(a, ctx: dict | None = None) -> dict:
    imf, cli, fred, px, fund, fetch_meta = gather(a.demo, a.skip_fundamentals)
    if ctx is not None:
        ctx.update(px=px, cli=cli, fred=fred, geo_cache=(fetch_meta.get("geo") or {}).get("cache"),
                   sector_weights=(fetch_meta.get("sector_weights") or {}).get("weights"),
                   ciks={t: r["cik"] for t, r in ((fetch_meta.get("sec") or {}).get("results") or {}).items() if r.get("cik")})
    now = datetime.now(timezone.utc)
    year = a.year or now.year

    macro_rows, us_ctx = scoring.us_macro(fred)
    cdf, regime = scoring.score_countries(imf["data"], cli, px, us_ctx, year)
    sdf = scoring.score_sectors(px, regime["global_tilts"])
    idf = scoring.score_industries(px, regime["global_tilts"], regime["global_infl_dir"])
    # Phase 2: verify fundamentals; scoring sees anomalous/unreliable inputs as missing, never favourable.
    tickers = stock_tickers()
    fm_fund = fetch_meta.get("fundamentals", {})
    sec_meta = fetch_meta.get("sec", {})
    last_close = {t: float(px[t].dropna().iloc[-1]) for t in tickers if t in px and px[t].notna().any()}
    retrieved = {t: fm_fund.get("per_ticker_retrieved_at", {}).get(t) or fm_fund.get("retrieved_at") for t in tickers}
    vreports, fund_for_scoring, vsummary = verify.verify_all(fund, tickers, sec_meta.get("results"),
                                                             last_close, retrieved, now.date())
    kdf = scoring.score_stocks(px, fund_for_scoring, regime["global_tilts"])

    src = sources.build_sources(imf, cli, fred, px, fund, fetch_meta, year, now.date(),
                                price_tickers(), stock_tickers())
    # Same keys and types as before; counts now mean valid records against eligible denominators.
    coverage = {
        "imf": {k: v["valid"] for k, v in src["imf"]["indicators"].items()},
        "oecd_cli": src["oecd_cli"]["valid"], "fred": src["fred"]["valid"],
        "prices": src["prices"]["valid"], "fundamentals": src["fundamentals"]["valid"],
    }

    cdf = cdf.sort_values("score", ascending=False)
    data = {
        "meta": {
            "generated": now.strftime("%Y-%m-%dT%H:%MZ"),
            "demo": a.demo,
            "year": year,
            "imf_vintage": imf.get("vintage"),
            "price_asof": src["prices"]["latest_observation"],
            "coverage": coverage,
            "sources": src,
            "freshness": {k: v["freshness"]["status"] for k, v in src.items()},
            "validation": {"rules": config.VALIDATION, "checked_at": sources.utcnow()},
            "model": governance.model_info(),
            "weights": {"country": config.COUNTRY_WEIGHTS, "sector": config.SECTOR_WEIGHTS,
                        "stock": config.STOCK_WEIGHTS},
            "phase_notes": config.PHASE_NOTE,
        },
        "regime": {k: (v if not isinstance(v, float) else num(v)) for k, v in regime.items()},
        "us_macro": macro_rows,
        "countries": records(cdf, ["iso_num", "name", "etf", "score", "coverage", "rank", "phase", "quadrant",
                                   "infl_dir", "gdp_cur", "gdp_next", "gdp_trend", "cpi_cur", "cpi_next",
                                   "unemp_cur", "unemp_next", "cli", "cli_3m", "cli_asof", "cli_hist",
                                   "etf_6m", "etf_12_1", "etf_trend", "s_growth", "s_inflation", "s_labor",
                                   "s_lead", "s_market", "tilts"], "iso3"),
        "sectors": records(sdf, ["name", "etf", "score", "coverage", "rank", "tilt", "mom_6m", "mom_12_1",
                                 "rel_6m", "trend", "s_regime", "s_momentum", "s_trend"], "code"),
        "industries": records(idf, ["name", "sector", "score", "rank", "tilt", "mom_6m", "mom_12_1", "trend"],
                              "etf"),
        "stocks": records(kdf, ["name", "sector", "country", "score", "coverage", "rank", "mcap", "fpe", "roe",
                                "op_margin", "upside", "rec", "mom_12_1", "mom_6m", "s_regime", "s_momentum",
                                "s_quality", "s_value", "s_analyst", "why"], "ticker"),
    }
    min_cov = config.VERIFICATION["provisional_min_coverage"]
    for st in data["stocks"]:
        rep = vreports.get(st["ticker"], {})
        reasons = list(rep.get("provisional_reasons", []))
        if st.get("coverage") is not None and st["coverage"] < min_cov:
            reasons.append(f"score uses {st['coverage']:.0%} of factor weight (< {min_cov:.0%})")
        st["provisional"] = bool(reasons)
        st["provisional_reasons"] = reasons
        st["verification"] = rep
    # Phase 3: industry proxy, trailing P/E (display only) and exposure-weighted macro alignment.
    cscores = {c["iso3"]: c.get("score") for c in data["countries"]}
    geo_cache = (fetch_meta.get("geo") or {}).get("cache") or {}
    today = now.date().isoformat()
    geo_counts = {"ok": 0, "unavailable": 0}
    for st in data["stocks"]:
        raw = fund.get(st["ticker"]) or {}
        st["industry"] = raw.get("industry")
        st["industry_etf"] = config.INDUSTRY_MAP.get(raw.get("industry") or "")
        st["tpe"] = num(raw.get("trailingPE"))
        filing = geo.filing_as_of((geo_cache.get(st["ticker"]) or {}).get("filings", []), today)
        st["geo"] = geo.exposure(filing, cscores)
        geo_counts["ok" if st["geo"]["status"] == "ok" else "unavailable"] += 1
    # Phase 6A: industry-aware stock score (stock-v2, research) beside the unchanged production score
    try:
        _stock_v2(data, fund, fund_for_scoring, sec_meta.get("results"), fetch_meta.get("sec_financials"), vreports, ctx,
                  getattr(a, "history_dir", None) or HISTORY_DIR)
    except Exception:  # noqa: BLE001 - research output must never block the production build
        log.exception("stock-v2 scoring failed; production stock scores unaffected")
    gm = fetch_meta.get("geo") or {}
    data["meta"]["geography"] = {
        "label": "SEC XBRL geographic revenue segments (annual reports)",
        "attempted_at": gm.get("attempted_at"), "retrieved_at": gm.get("retrieved_at"),
        "companies_cached": len(geo_cache), "stocks_with_exposure": geo_counts["ok"],
        "stocks_without_exposure": geo_counts["unavailable"], "stats": gm.get("stats"),
        "method": geo.__doc__.split("Exposure model", 1)[1].strip() if "Exposure model" in (geo.__doc__ or "") else None,
    }
    # Phase 4 / M1: explainable country analysis (vs the previous archived snapshot when one exists)
    prev_date, prev = history.previous_snapshot(getattr(a, "history_dir", None) or HISTORY_DIR, today)
    prev_c = {r["iso3"]: r for r in history.unpack((prev or {}).get("countries"))}
    try:
        fdet = narrative.factor_detail(data["countries"])
    except Exception:  # noqa: BLE001  presentation layer: never allowed to break the production build
        log.exception("country factor detail failed")
        fdet = {}
    for c in data["countries"]:
        c["explain"] = explain.explain_country(c, c["iso3"], year, prev_c.get(c["iso3"]), prev_date)
        # Phase 6B revision: per-factor methodology and a reproducible analytical overview (presentation only)
        if c["iso3"] in fdet:
            try:
                c["explain"]["factors"] = fdet[c["iso3"]]
                c["explain"]["narrative"] = narrative.country_narrative(c, fdet[c["iso3"]], year)
            except Exception:  # noqa: BLE001
                log.exception("narrative failed for %s", c["iso3"])
    # Phase 4 / M2-M3: recommendations and model portfolios
    swm = fetch_meta.get("sector_weights") or {}
    data["recommendations"], data["portfolio"] = recommendations_and_portfolios(cdf, idf, px, data["stocks"], regime,
                                                                                swm.get("weights"))
    data["recommendations"]["sector_weights"] = {"weights": swm.get("weights") or {}, "retrieved_at": swm.get("retrieved_at")}
    # Stage 6 research model (paper mode): macro allocation separated from relative selection
    try:
        data["allocation"] = allocation.build(idf, regime, cdf)
    except Exception:  # noqa: BLE001 - research output must never block the production build
        log.exception("research allocation failed; production output unaffected")
    data["meta"]["methodology"] = {"phase_tilts": config.PHASE_TILTS, "inflation_tilt": config.INFLATION_TILT,
                                   "exposure": config.EXPOSURE, "geo_regions": {k: list(v) for k, v in config.GEO["regions"].items()},
                                   "geo_keywords": config.GEO["keywords"], "geo_iso2": config.GEO["iso2"],
                                   "industry_map": config.INDUSTRY_MAP}
    data["meta"]["verification"] = {
        "summary": {**vsummary, "provisional": sum(1 for st in data["stocks"] if st["provisional"])},
        "sec_source": verify.sec_source_report(sec_meta.get("results"), tickers, now.date(), sec_meta),
        "rules": config.VERIFICATION,
        "notes": ["Reported metrics are checked against recalculation or SEC Company Facts; forward EPS, "
                  "forward P/E inputs and consensus targets are analyst estimates and cannot be verified "
                  "against filings.",
                  "Forward P/E 'verified' means only that it matches price / forward EPS; debt/equity is "
                  "not independently verified because debt definitions vary.",
                  "Anomalous or unreliable inputs are excluded from scoring (treated as missing) and the "
                  "stock's score is marked provisional; raw provider values are preserved."],
    }
    for c in data["countries"]:
        if isinstance(c.get("tilts"), dict):
            c["tilts"] = {k: num(v) for k, v in c["tilts"].items()}
    data["regime"]["global_tilts"] = {k: num(v) for k, v in data["regime"]["global_tilts"].items()}
    return data


if __name__ == "__main__":
    sys.exit(main())
