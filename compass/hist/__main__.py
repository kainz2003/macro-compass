"""python -m compass.hist <command>

  membership [--force]                          rebuild S&P 500 intervals; print the quality report
  ciks [--start 2009-01-01] [--limit N]         resolve every ticker that was a member since --start to a CIK
  sec [--tickers A B] [--start ..] [--limit N]  download / refresh Company Facts (throttled, cached, incremental)
  pit TICKER DATE [--items revenue net_income]  point-in-time snapshot for one company
  coverage [--start ..] [--step-months 1]       share of members on each decision date with usable PIT fundamentals
  prices [--tickers A B] [--max-symbols N]      Tiingo prices for removed members, validated (budgeted, resumable)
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


def _count(it):
    out = {}
    for x in it:
        out[x] = out.get(x, 0) + 1
    return out


if __name__ == "__main__":
    sys.exit(main())
