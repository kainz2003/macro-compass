
"""
Events & Earnings pipeline: earnings detection, statement refresh, official reconciliation, TTM, valuation
snapshots and the website's events data.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from . import config, fetchers, financials, fundamentals_audit as fa, history
from .sources import utcnow

log = logging.getLogger("earnings")
SCHEMA = 1
TTM_ITEMS = ("revenue", "operating_income", "net_income", "ocf", "capex", "eps_diluted")
RECON_ITEMS = ("revenue", "net_income")

# MIC codes identifying US exchanges.
US_MICS = {"XNYS", "XNAS", "XASE", "ARCX", "BATS", "IEXG"}


class StoreError(RuntimeError):
    pass


# ------------------------------------------------------------------ storage
def load_strict(path: Path, default: dict) -> dict:
    """Existing file must parse; a corrupt store is never silently replaced by an empty one."""
    p = Path(path)
    if not p.exists():
        return json.loads(json.dumps(default))
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise StoreError(f"{p} is not valid JSON ({e}); refusing to overwrite it") from e
    if not isinstance(d, dict):
        raise StoreError(f"{p}: expected an object")
    return d


def save(path: Path, obj: dict) -> bool:
    """Atomic write, skipped when the content is unchanged."""
    p, new = Path(path), history.clean(obj)
    if p.exists():
        try:
            if json.loads(p.read_text(encoding="utf-8")) == new:
                return False
        except json.JSONDecodeError:
            raise StoreError(f"{p} is not valid JSON; refusing to overwrite it")
    history.write_json_atomic(p, new)
    return True


def _append(series: list, retrieved: str, value) -> bool:
    """Append unless the latest recorded value is identical."""
    if value is None:
        return False
    if series and series[-1][1] == value:
        return False
    series.append([retrieved, value])
    return True


def merge_yahoo(store: dict, sym: str, res: dict, today: str) -> dict:
    """Merge one successful Yahoo response into the private store."""
    s = store["symbols"].setdefault(
        sym,
        {"statements": {"quarterly": {}, "annual": {}}, "events": {}, "estimates": {}, "calendar": []},
    )
    s["last_checked"] = today
    ts = res["retrieved_at"]
    new = {"statement_periods": 0, "reported_events": []}

    for kind in ("quarterly", "annual"):
        for item, vals in (res.get("statements") or {}).get(kind, {}).items():
            it = s["statements"][kind].setdefault(item, {})
            for end, v in vals.items():
                fresh = end not in it
                if _append(it.setdefault(end, []), ts, v) and fresh:
                    new["statement_periods"] += 1

    cal = res.get("calendar") or {}
    nxt = sorted(d for d in cal.get("next_earnings") or [] if d >= today)
    _append(s["calendar"], ts, nxt[0] if nxt else None)

    for k in ("eps_average", "revenue_average"):
        if nxt:
            _append(s["estimates"].setdefault(f"{nxt[0]}:{k}", []), ts, cal.get(k))

    for e in res.get("earnings_history") or []:
        ev = s["events"].setdefault(e["date"], {})
        had_actual = bool(ev.get("eps_actual"))
        for k in ("eps_estimate", "eps_actual", "surprise_pct"):
            _append(ev.setdefault(k, []), ts, e.get(k))
        if e.get("eps_actual") is not None and not had_actual and e["date"] <= today:
            new["reported_events"].append(e["date"])

    return new


def latest(series: list | None):
    return series[-1][1] if series else None


# ------------------------------------------------------------------ scope
def select_scope(universe: dict, production: set, mode: str, limit: int, tickers: list[str], store: dict, today: date) -> list[dict]:
    comps = [c for c in universe["companies"] if c.get("yahoo")]

    if mode == "tickers":
        want = {t.upper() for t in tickers}
        return [
            c for c in comps
            if (c.get("ticker") or "").upper() in want or (c.get("yahoo") or "").upper() in want
        ]

    if mode == "full":
        return comps

    if mode == "sample":
        us = sorted(
            (c for c in comps if c.get("mic") in US_MICS),
            key=lambda c: (c["ticker"] not in production, c["ticker"]),
        )
        by = defaultdict(list)
        for c in comps:
            if c.get("mic") not in US_MICS:
                by[c.get("index_country")].append(c)

        n_intl, keys = limit - limit // 2, sorted(by)
        order = [
            keys[round(i * len(keys) / n_intl) % len(keys)]
            for i in range(min(n_intl, len(keys)))
        ] if keys else []
        order += [k for k in keys if k not in order]

        intl = []
        while len(intl) < n_intl and any(by.values()):
            for k in order:
                if by.get(k) and len(intl) < n_intl:
                    intl.append(by[k].pop(0))
        return us[: limit // 2] + intl

    E = config.EARNINGS
    lo = (today - timedelta(days=E["days_back"])).isoformat()
    hi = (today + timedelta(days=E["days_ahead"])).isoformat()

    def prio(c):
        s = store["symbols"].get(c["yahoo"]) or {}
        nxt, chk = latest(s.get("calendar")), s.get("last_checked")
        if nxt and lo <= nxt <= hi:
            return (0, nxt)
        if not chk:
            return (1, "")
        if (today - date.fromisoformat(chk)).days >= E["rotation_days"]:
            return (2, chk)
        return (9, chk)

    ranked = sorted(comps, key=prio)
    return [c for c in ranked if prio(c)[0] < 9][: min(limit, E["max_per_run"])]


# ------------------------------------------------------------------ official data, reconciliation, TTM
def sec_snapshot(fin: dict, retrieved: str) -> dict | None:
    """TTM and latest filing from a parsed Company Facts document."""
    if (fin or {}).get("status") != "ok":
        return None

    ttm = {
        k: {"value": v["value"], "end": v["end"], "filed": v.get("filed")}
        for k, v in (fin.get("ttm") or {}).items()
        if k in TTM_ITEMS
    }
    filed = [
        v.get("filed")
        for v in list((fin.get("ttm") or {}).values()) + list((fin.get("instant") or {}).values())
        if v.get("filed")
    ]
    ends = [v["end"] for v in (fin.get("instant") or {}).values() if v.get("end")]

    if not filed or not ends:
        return None

    return {
        "source": "SEC Company Facts (us-gaap XBRL)",
        "retrieved_at": retrieved,
        "latest_filed": max(filed),
        "period_end": max(ends),
        "currency": fin.get("currency"),
        "ttm": ttm,
    }


def yahoo_ttm(store_sym: dict) -> dict:
    """Sum four consecutive quarters; otherwise do not compute."""
    out = {}
    q = (store_sym.get("statements") or {}).get("quarterly") or {}

    for item in ("revenue", "operating_income", "net_income", "ocf", "capex"):
        ends = sorted(q.get(item) or {})[-4:]
        if len(ends) < 4:
            continue
        ds = [date.fromisoformat(e) for e in ends]
        if not all(80 <= (b - a).days <= 100 for a, b in zip(ds, ds[1:])):
            continue
        vals = [latest(q[item][e]) for e in ends]
        if any(v is None for v in vals):
            continue
        out[item] = {"value": sum(vals), "end": ends[-1], "quarters": ends}

    return out


def reconcile(store_sym: dict, sec_hist: dict | None, tol: float) -> dict:
    """Yahoo annual values vs SEC annual values for matching fiscal year ends."""
    if not sec_hist:
        return {"status": "no official source"}

    ann = (store_sym.get("statements") or {}).get("annual") or {}
    checks = []

    for item in RECON_ITEMS:
        sh = ((sec_hist.get(item) or {}).get("obs")) or {}
        for yend, ys in (ann.get(item) or {}).items():
            yd = date.fromisoformat(yend)
            m = next(
                (e for e in sh if abs((date.fromisoformat(e) - yd).days) <= 10),
                None,
            )
            if m is None:
                continue
            sv = max(sh[m], key=lambda x: x[0])[1]
            yv = latest(ys)
            if sv and yv is not None:
                checks.append({
                    "item": item,
                    "period_end": m,
                    "sec": sv,
                    "yahoo": yv,
                    "diff": round(abs(yv - sv) / abs(sv), 4),
                })

    if not checks:
        return {"status": "no overlapping period"}

    bad = [c for c in checks if c["diff"] > tol]
    return {
        "status": "mismatch" if bad else "reconciled",
        "checks": checks[-6:],
        "mismatches": bad,
    }


def expected_next_report(sec_hist: dict | None) -> dict | None:
    """Estimate next filing from historical SEC filing cadence."""
    obs = ((sec_hist or {}).get("assets") or {}).get("obs") or {}
    rows = sorted((e, min(v[0] for v in vs)) for e, vs in obs.items())[-8:]
    if len(rows) < 3:
        return None

    lags = sorted(
        (date.fromisoformat(f) - date.fromisoformat(e)).days
        for e, f in rows
    )
    lag = lags[len(lags) // 2]
    nxt = date.fromisoformat(rows[-1][0]) + timedelta(days=91)

    return {
        "date": (nxt + timedelta(days=lag)).isoformat(),
        "basis": "estimate from SEC filing cadence",
        "median_lag_days": lag,
    }


# ------------------------------------------------------------------ collect
def collect(universe: dict, data: dict, docs: Path, private: Path, mode: str, limit: int, tickers: list[str],
            today: date | None = None, yahoo_fetch=None, sec_fetch=None) -> dict:
    today = today or date.today()
    tday, ts = today.isoformat(), utcnow()
    E = config.EARNINGS

    ystore = load_strict(
        private / "yahoo.json",
        {"schema": SCHEMA, "licence": "Yahoo: no redistribution licence; private", "symbols": {}},
    )
    snaps = load_strict(docs / "history/earnings_snapshots.json", {"schema": SCHEMA, "companies": {}})
    uarch = load_strict(
        docs / "history/fundamentals_universe.json",
        {"schema": 1, "companies": {}, "note": "SEC Company Facts history for universe companies outside production (append-only)"},
    )
    parch = load_strict(docs / "history/fundamentals.json", {"companies": {}})
    production = {s["ticker"] for s in data.get("stocks", [])}
    scope = select_scope(universe, production, mode, limit, tickers, ystore, today)
    log.info("scope %s: %d companies", mode, len(scope))

    yres = (yahoo_fetch or fetchers.fetch_earnings_yf)([c["yahoo"] for c in scope])
    sec_names = [
        c["ticker"] for c in scope
        if c.get("sec_filer") and c.get("mic") in US_MICS
    ]
    sres = (sec_fetch or fetchers.fetch_sec)(sec_names) if sec_names else {}

    report = {
        "date": tday,
        "mode": mode,
        "scope": len(scope),
        "yahoo": defaultdict(int),
        "sec": defaultdict(int),
        "new_yahoo_reports": [],
        "new_official_filings": [],
        "production_new_filings": [],
        "reconciliation": defaultdict(int),
        "failures": [],
    }

    for c in scope:
        sym, t = c["yahoo"], c["ticker"]
        r = yres.get(sym) or {"status": "fetch_failed", "reason": "no response"}
        report["yahoo"][r["status"]] += 1
        if r["status"] != "ok":
            report["failures"].append({"ticker": t, "provider": "yahoo", "reason": r.get("reason")})
            continue
        new = merge_yahoo(ystore, sym, r, tday)
        if new["reported_events"]:
            report["new_yahoo_reports"].append({"ticker": t, "dates": new["reported_events"]})

    fresh = {}
    for t in sec_names:
        r = sres.get(t) or {"status": "fetch_failed"}
        fin = r.get("financials") or {}
        report["sec"][fin.get("status") or r.get("status") or "unknown"] += 1

        if fin.get("status") == "ok":
            fresh[t] = fin.get("history")
        if fin.get("status") != "ok":
            if r.get("status") in ("fetch_failed", "parse_failed"):
                report["failures"].append({"ticker": t, "provider": "sec", "reason": r.get("reason")})
            continue

        if t not in production:
            old = (uarch["companies"].get(t) or {}).get("history")
            uarch["companies"][t] = {
                "currency": fin.get("currency"),
                "history": financials.merge_history(old, fin.get("history")),
            }

        sn = sec_snapshot(fin, r.get("retrieved_at") or ts)
        if not sn:
            continue

        lst = snaps["companies"].setdefault(t, [])
        if not lst or sn["latest_filed"] > lst[-1]["latest_filed"]:
            lst.append(sn)
            report["new_official_filings"].append({
                "ticker": t,
                "filed": sn["latest_filed"],
                "period_end": sn["period_end"],
            })
            if t in production:
                report["production_new_filings"].append(t)

    for c in scope:
        s = ystore["symbols"].get(c["yahoo"])
        if not s:
            continue

        hist = None
        if c.get("mic") in US_MICS:
            old = (
                parch["companies"].get(c["ticker"])
                or uarch["companies"].get(c["ticker"])
                or {}
            ).get("history")
            hist = financials.merge_history(old, fresh.get(c["ticker"])) if (old or fresh.get(c["ticker"])) else None

        rec = reconcile(s, hist, E["reconcile_tolerance"])
        s["reconciliation"] = rec | {"checked": tday}
        s["ttm_yahoo"] = yahoo_ttm(s)
        report["reconciliation"][rec["status"]] += 1

    save(private / "yahoo.json", ystore)
    save(docs / "history/earnings_snapshots.json", snaps)
    save(docs / "history/fundamentals_universe.json", uarch)

    report = json.loads(json.dumps(report))
    report["rebuild"] = bool(report["production_new_filings"])
    save(private / "last_collect.json", report)
    return report


# ------------------------------------------------------------------ finalize
def valuation_snapshots(docs: Path, data: dict, today: date) -> dict:
    """Append today's production valuations only for companies with verified SEC statements."""
    vals = load_strict(
        docs / "history/valuations.json",
        {
            "schema": SCHEMA,
            "companies": {},
            "note": "dated snapshots of production valuations; appended only on verified statements",
        },
    )
    idx = load_strict(docs / "companies/index.json", {"companies": {}}).get("companies", {})
    parch = load_strict(docs / "history/fundamentals.json", {"companies": {}})["companies"]
    stocks = {s["ticker"]: s for s in data.get("stocks", [])}
    out = {"appended": [], "skipped": [], "comparisons": []}

    for t, v in idx.items():
        s = stocks.get(t) or {}
        row = fa.classify(
            {"ticker": t, "mic": "XNYS"},
            parch.get(t),
            None,
            {},
            today,
        )

        reason = None

        if v.get("val_status") != "valued" or v.get("value_per_share") is None:
            reason = f"valuation status {v.get('val_status')}"
        elif row["fundamentals_status"] != "verified":
            reason = "statements not verified: " + "; ".join(
                row.get("partial_reasons") or ["no SEC statements"]
            )

        if reason:
            out["skipped"].append({"ticker": t, "reason": reason})
            continue

        snap = {
            "date": today.isoformat(),
            "value_per_share": v["value_per_share"],
            "upside": v.get("upside"),
            "method": v.get("method"),
            "confidence": s.get("val_conf"),
            "statements_latest_filed": row["latest_filing_date"],
            "basis": "production valuation engine (compass.valuation) on SEC statements",
        }

        lst = vals["companies"].setdefault(t, [])
        prev = lst[-1] if lst else None

        if prev and prev["date"] == snap["date"]:
            continue

        if prev and all(
            prev.get(k) == snap.get(k)
            for k in ("value_per_share", "method", "statements_latest_filed")
        ):
            continue

        lst.append(snap)
        out["appended"].append(t)

        if prev:
            ch = (
                snap["value_per_share"] / prev["value_per_share"] - 1
                if prev["value_per_share"]
                else None
            )
            out["comparisons"].append({
                "ticker": t,
                "previous": prev,
                "current": snap,
                "change": None if ch is None else round(ch, 4),
                "method_changed": prev.get("method") != snap.get("method"),
            })

    save(docs / "history/valuations.json", vals)
    return out


def _change(a, b):
    return None if a is None or b in (None, 0) else round(a / b - 1, 4)


def build_events(universe: dict, data: dict, docs: Path, private: Path, today: date, valrun: dict, publish_yahoo: bool) -> tuple[dict, dict]:
    E = config.EARNINGS
    lo = (today - timedelta(days=E["days_back"])).isoformat()
    hi = (today + timedelta(days=E["days_ahead"])).isoformat()

    ystore = load_strict(private / "yahoo.json", {"symbols": {}})
    snaps = load_strict(docs / "history/earnings_snapshots.json", {"companies": {}})["companies"]
    parch = load_strict(docs / "history/fundamentals.json", {"companies": {}})["companies"]
    uarch = load_strict(docs / "history/fundamentals_universe.json", {"companies": {}})["companies"]
    names = {c["ticker"]: c for c in universe["companies"]}

    upcoming_pub, upcoming_y, recent, surprises = [], [], [], []

    for t, c in names.items():
        hist = (parch.get(t) or uarch.get(t) or {}).get("history")
        ex = expected_next_report(hist) if hist else None
        if ex and lo <= ex["date"] <= hi:
            upcoming_pub.append({
                "ticker": t,
                "name": c.get("name"),
                "country": c.get("index_country"),
                "expected": ex["date"],
                "basis": ex["basis"],
            })

        s = ystore["symbols"].get(c.get("yahoo") or "")
        if s:
            nxt = latest(s.get("calendar"))
            if nxt and today.isoformat() <= nxt <= hi:
                est = s.get("estimates") or {}
                upcoming_y.append({
                    "ticker": t,
                    "name": c.get("name"),
                    "country": c.get("index_country"),
                    "date": nxt,
                    "eps_estimate": latest(est.get(f"{nxt}:eps_average")),
                    "revenue_estimate": latest(est.get(f"{nxt}:revenue_average")),
                    "source": "Yahoo (unverified)",
                })

            for d, ev in (s.get("events") or {}).items():
                if lo <= d <= today.isoformat() and latest(ev.get("eps_actual")) is not None:
                    pre = [
                        x for x in (s.get("estimates") or {}).get(f"{d}:revenue_average", [])
                        if x[0][:10] <= d
                    ]
                    rev_act = None
                    q = ((s.get("statements") or {}).get("quarterly") or {}).get("revenue") or {}
                    ends = [
                        e for e in q
                        if e <= d and (date.fromisoformat(d) - date.fromisoformat(e)).days <= 75
                    ]
                    if ends:
                        rev_act = latest(q[max(ends)])
                    rev_est = pre[-1][1] if pre else None

                    surprises.append({
                        "ticker": t,
                        "date": d,
                        "eps_actual": latest(ev.get("eps_actual")),
                        "eps_estimate": latest(ev.get("eps_estimate")),
                        "eps_surprise_pct": latest(ev.get("surprise_pct")),
                        "revenue_actual": rev_act,
                        "revenue_estimate": rev_est,
                        "revenue_surprise_pct": None if rev_act is None or not rev_est else round((rev_act / rev_est - 1) * 100, 2),
                        "reconciliation": (s.get("reconciliation") or {}).get("status"),
                        "source": "Yahoo (unverified)",
                    })

    for t, lst in snaps.items():
        if not lst or not (lo <= lst[-1]["latest_filed"] <= today.isoformat()):
            continue
        cur, prev = lst[-1], (lst[-2] if len(lst) > 1 else None)
        recent.append({
            "ticker": t,
            "name": (names.get(t) or {}).get("name"),
            "filed": cur["latest_filed"],
            "period_end": cur["period_end"],
            "currency": cur.get("currency"),
            "ttm": cur["ttm"],
            "source": cur["source"],
            "verification": "SEC (official)",
            "changes_vs_previous_filing": {
                k: _change(
                    (cur["ttm"].get(k) or {}).get("value"),
                    ((prev or {}).get("ttm", {}).get(k) or {}).get("value"),
                )
                for k in TTM_ITEMS
            } if prev else None,
        })

    cov = {
        "universe": len(names),
        "yahoo_tracked": len(ystore["symbols"]),
        "sec_snapshots": len(snaps),
        "reconciled": sum(
            1 for s in ystore["symbols"].values()
            if (s.get("reconciliation") or {}).get("status") == "reconciled"
        ),
        "mismatch": sum(
            1 for s in ystore["symbols"].values()
            if (s.get("reconciliation") or {}).get("status") == "mismatch"
        ),
    }

    base = {
        "meta": {
            "generated": utcnow(),
            "schema": SCHEMA,
            "window": {"from": lo, "to": hi},
            "coverage": cov,
            "licence": {
                "sec": "US government work (public domain)",
                "yahoo": "no redistribution licence: withheld from the public file unless EARNINGS['publish_yahoo_fields']",
            },
            "yahoo_fields_published": publish_yahoo,
        },
        "upcoming": sorted(upcoming_pub, key=lambda x: x["expected"]),
        "recent_filings": sorted(recent, key=lambda x: x["filed"], reverse=True),
        "valuation_changes": valrun.get("comparisons", []),
        "valuations_not_updated": valrun.get("skipped", []),
        "thesis_changes": {
            "status": "not_available",
            "reason": "investment-thesis monitoring is a later stage (Stage 9)",
        },
    }

    private_doc = base | {
        "upcoming_yahoo": sorted(upcoming_y, key=lambda x: x["date"]),
        "surprises": sorted(surprises, key=lambda x: x["date"], reverse=True),
    }
    public_doc = private_doc if publish_yahoo else base | {
        "upcoming_yahoo": {"status": "withheld", "reason": "licence"},
        "surprises": {"status": "withheld", "reason": "licence"},
    }

    return public_doc, private_doc


def finalize(universe: dict, data: dict, docs: Path, private: Path, today: date | None = None) -> dict:
    today = today or date.today()
    valrun = valuation_snapshots(docs, data, today)
    pub, priv = build_events(universe, data, docs, private, today, valrun, config.EARNINGS["publish_yahoo_fields"])
    save(docs / "events.json", pub)
    save(private / "events_private.json", priv)
    return {
        "valuations_appended": len(valrun["appended"]),
        "valuations_skipped": len(valrun["skipped"]),
        "upcoming": len(pub["upcoming"]),
        "recent_filings": len(pub["recent_filings"]),
        "surprises_private": len(priv["surprises"]),
    }


# ------------------------------------------------------------------ CLI
def _summary(title: str, obj: dict) -> None:
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"### {title}\n\n```json\n{json.dumps(obj, indent=1)[:6000]}\n```\n")


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["collect", "finalize"])
    ap.add_argument("--scope", choices=["sample", "due", "tickers", "full"], default="due")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--tickers", default="")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument(
        "--private",
        type=Path,
        default=Path(os.environ.get("EARNINGS_PRIVATE_DIR") or config.EARNINGS["private_dir"]),
    )
    a = ap.parse_args(argv)

    rd = lambda p: load_strict(p, {})  # noqa: E731
    universe = rd(a.docs / "research/global/universe.json")
    data = rd(a.docs / "data.json")

    if not universe.get("companies"):
        log.error("universe file missing or empty")
        return 1

    try:
        if a.step == "collect":
            limit = a.limit if a.scope != "full" else 10 ** 6
            rep = collect(
                universe,
                data,
                a.docs,
                a.private,
                a.scope,
                limit,
                [x.strip() for x in a.tickers.split(",") if x.strip()],
            )
            if os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                    f.write(f"rebuild={'true' if rep['rebuild'] else 'false'}\n")
            _summary(
                "Earnings collect",
                {k: v for k, v in rep.items() if k != "failures"} | {"failures": len(rep["failures"])},
            )
            log.info(
                "collect: %s",
                json.dumps({k: rep[k] for k in ("scope", "yahoo", "sec", "reconciliation", "rebuild")}),
            )
            ok = rep["scope"] == 0 or (rep["yahoo"].get("ok", 0) + rep["sec"].get("ok", 0)) > 0
            if not ok:
                log.error("every provider request failed; stores were left as they were")
                return 1
        else:
            rep = finalize(universe, data, a.docs, a.private)
            _summary("Earnings finalize", rep)
            log.info("finalize: %s", json.dumps(rep))

    except StoreError as e:
        log.error("%s", e)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
