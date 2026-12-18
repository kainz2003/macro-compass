"""python -m compass.hist <command>

  membership [--force]                          rebuild S&P 500 intervals; print the quality report
  ciks [--start 2009-01-01] [--limit N]         resolve every ticker that was a member since --start to a CIK
  sec [--tickers A B] [--start ..] [--limit N]  download / refresh Company Facts (throttled, cached, incremental)
  pit TICKER DATE [--items revenue net_income]  point-in-time snapshot for one company
  coverage [--start ..] [--step-months 1]       share of members on each decision date with usable PIT fundamentals
  prices [--tickers A B] [--max-symbols N]      Tiingo prices for removed members, validated (budgeted, resumable)
  study [--start 2011-07-01] [--out PATH]       factor ICs + walk-forward (derived statistics only are written)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from . import ciks as C, membership as M, sec as S

def _dates(start: str, step: int, end: str | None = None) -> list[str]:
    y, m = int(start[:4]), int(start[5:7])
    end = end or date.today().isoformat()
    out = []
    while f"{y:04d}-{m:02d}-01" <= end:
        out.append(f"{y:04d}-{m:02d}-01")
        m += step
        y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="compass.hist")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("membership"); a.add_argument("--force", action="store_true")
    a = sub.add_parser("ciks"); a.add_argument("--start", default="2009-01-01"); a.add_argument("--limit", type=int); a.add_argument("--tickers", nargs="*")
    a = sub.add_parser("sec"); a.add_argument("--tickers", nargs="*"); a.add_argument("--start", default="2009-01-01")
    a.add_argument("--limit", type=int); a.add_argument("--force", action="store_true")
    a = sub.add_parser("pit"); a.add_argument("ticker"); a.add_argument("date"); a.add_argument("--items", nargs="*")
    a = sub.add_parser("coverage"); a.add_argument("--start", default="2010-01-01"); a.add_argument("--step-months", type=int, default=3)
    a = sub.add_parser("prices"); a.add_argument("--tickers", nargs="*"); a.add_argument("--start", default="2009-01-01")
    a.add_argument("--max-symbols", type=int)
    a = sub.add_parser("study"); a.add_argument("--start", default="2011-07-01"); a.add_argument("--out", default="claude/phase_d_results.json")
    a.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)

    m = M.build(force=getattr(args, "force", False) and args.cmd == "membership")
    if args.cmd == "membership":
        q = m["quality"]
        print(json.dumps({k: m[k] for k in ("as_of", "oldest_change", "n_changes_used", "n_future_changes")}
                         | {"tickers_ever": len(m["intervals"]), "conflicts": len(q["conflicts"]),
                            "count_min": q["count_min"], "count_max": q["count_max"],
                            "dates_outside_tolerance": q["dates_outside_tolerance"], "first_bad_date": q["first_bad_date"],
                            "count_by_year": q["count_by_year"], "changes_by_year": q["changes_by_year"]}, indent=1))
        return 0
    if args.cmd == "prices":
        from . import prices as P
        v = P.run(m, args.tickers or P.targets(m, args.start), start=args.start, max_symbols=args.max_symbols)
        print(json.dumps(P.summary(v), indent=1))
        return 0
    if args.cmd == "study":
        return _study(m, args)
    universe = args.tickers if getattr(args, "tickers", None) else M.ever_members(m, getattr(args, "start", "2009-01-01"), date.today().isoformat())
    if getattr(args, "limit", None):
        universe = universe[: args.limit]
    if args.cmd == "ciks":
        res = C.resolve(m, universe)
        got = [t for t in universe if res.get(t, {}).get("cik")]
        print(json.dumps({"tickers": len(universe), "resolved": len(got),
                          "by_method": _count(res[t].get("method") for t in got),
                          "unresolved": {t: res[t].get("name") for t in universe if not res.get(t, {}).get("cik")}}, indent=1))
        return 0
    cmap = C.resolve(m, universe)
    if args.cmd == "sec":
        stats = {"ok": 0, "not_found": 0, "no_cik": 0, "error": 0}
        for i, t in enumerate(universe):
            cik = cmap.get(t, {}).get("cik")
            if not cik:
                stats["no_cik"] += 1
                continue
            try:
                stats[S.fetch(cik, force=args.force)["status"]] += 1
            except RuntimeError as e:
                stats["error"] += 1
                print(f"{t}: {e}", file=sys.stderr)
            if (i + 1) % 50 == 0:
                print(f"{i + 1}/{len(universe)} {stats}", file=sys.stderr)
        cmap = C.link_predecessors(m, universe, lambda c: S.fetch(c))
        preds = {t: cmap[t]["predecessors"] for t in universe if cmap.get(t, {}).get("predecessors")}
        for t, ps in preds.items():
            for x in ps:
                S.fetch(x["cik"])
        stats["with_predecessor"] = len(preds)
        print(json.dumps(stats))
        return 0
    if args.cmd == "pit":
        cik = cmap.get(args.ticker.upper(), {}).get("cik")
        if not cik:
            print(f"{args.ticker}: no CIK"); return 1
        d = S.fetch(cik)
        print(json.dumps({"entity": d.get("entity"), "status": d.get("status"), "last_filed": d.get("last_filed"),
                          "pit": S.pit(d, args.date, args.items)}, indent=1))
        return 0
    if args.cmd == "coverage":
        docs, rows = {}, []
        have_doc = lambda c: S.store.path("sec", f"{int(c):010d}.json.gz").exists()  # noqa: E731
        for t in universe:                                     # each document read once; predecessor chain included
            v = cmap.get(t, {})
            chain = [x["cik"] for x in v.get("predecessors", [])] + ([v["cik"]] if v.get("cik") else [])
            if chain and all(have_doc(c) for c in chain):
                docs[t] = [S.fetch(c) for c in chain]
        for d in _dates(args.start, args.step_months):
            mem = M.members_on(m, d)
            no_cik = sum(1 for t in mem if t not in docs)
            have = sum(1 for t in mem if t in docs and len(S.pit_chain(docs[t], d, ["revenue", "net_income", "assets"])) == 3)
            rows.append({"date": d, "members": len(mem), "no_sec_doc": no_cik, "with_core_pit": have,
                         "share": round(have / max(len(mem), 1), 3)})
        print(json.dumps(rows))
        return 0
    return 2


def _study(m, args) -> int:
    import pandas as pd
    from . import panel as PN, prices as PR, study as ST, store
    ever = M.ever_members(m, "2009-01-01", date.today().isoformat())
    cur = M.members_on(m, date.today().isoformat())
    verdicts = store.read(store.path("prices", "verdicts.json.gz")) or {}
    px = PN.combine(PN.yahoo_daily(cur), PN.tiingo_daily(verdicts))
    adj, close = px["adj"], px["close"]
    me = PN.month_ends(adj.loc["2009-01-01":])
    me = me[me < pd.Timestamp(date.today().replace(day=1))]           # complete months only
    delist = PN.delist_info(adj, px["source"], me[-1])
    members = PN.membership_mask(m, me, adj.columns)
    uni = ST.universe(members, adj, delist)
    rets = PN.monthly_returns(adj, me)
    cmap = C.resolve(m, ever)
    pt = ST.pit_table(cmap, ever, me, force=args.force)
    raw = ST.price_factors(adj, me) | ST.fundamental_factors(pt, close, adj, me)
    raw.pop("_mcap", None)
    z = {k: ST.zscore(v.reindex(columns=uni.columns), uni) for k, v in raw.items()}
    labels = {h: ST.forward_returns(rets, delist, h).reindex(index=me, columns=uni.columns).where(uni) for h in ST.HORIZONS}
    ic, series = ST.ic_table(z, labels, args.start)
    wf = ST.walk_forward(z, {f: series[(f, 1)] for f in z}, uni, rets, delist, "2009-01-01")
    removed = PR.targets(m)
    cov = pd.DataFrame({"members": members.sum(1), "in_universe": uni.sum(1)})
    out = {"generated": date.today().isoformat(), "research_only": True, "decision_start": args.start,
           "price_sources": {"current_members": "Yahoo Finance (adjusted, survivors only)",
                             "removed_members": "Tiingo EOD, validated per series (name + window)"},
           "removed_members": {"total": len(removed), "with_validated_prices": sum(1 for t in removed if verdicts.get(t, {}).get("ok")),
                               "download_complete": "_paused" not in verdicts and all(t in verdicts for t in removed)},
           "member_months_priced_share": float(cov["in_universe"].sum() / cov["members"].sum()),
           "coverage_by_year": {str(y): round(float(g["in_universe"].sum() / g["members"].sum()), 4) for y, g in cov.groupby(cov.index.year)},
           "fundamental_coverage_by_year": {k: {str(y): round(float((v.where(uni).notna().sum(1) / uni.sum(1))[v.index.year == y].mean()), 3)
                                                for y in sorted(set(me.year))} for k, v in raw.items() if k in ST.FUND_FACTORS and k in ("ey", "roa", "bm")},
           "ic": ic.round(5).to_dict("records"), "walk_forward": wf}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1, default=lambda x: None if x != x else float(x))
    sig = ic[(ic.q_bh <= 0.05) & (ic.mean_ic > 0)][["factor", "h", "mean_ic", "nw_t", "q_bh"]]
    print(json.dumps({k: out[k] for k in ("removed_members", "member_months_priced_share")}, indent=1))
    print(sig.to_string(index=False) if len(sig) else "no factor x horizon positive at BH q<=0.05")
    print(json.dumps({k: {"excess_ann_mean": wf[k]["excess_ann_mean"], "ci": wf[k]["excess_ci95"]} for k in ("last_price", "minus_30", "minus_100") if k in wf}))
    return 0


def _count(it):
    out = {}
    for x in it:
        out[x] = out.get(x, 0) + 1
    return out


if __name__ == "__main__":
    sys.exit(main())
