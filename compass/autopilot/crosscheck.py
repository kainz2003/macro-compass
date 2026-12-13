"""Second price source for the paper portfolio: Tiingo end-of-day closes compared with the stored Yahoo bars.

Fail-closed rules (all thresholds in config `second_source`):
  * provider unavailable (no key, HTTP error, quota)        -> no new orders this cycle (when `required`)
  * a HELD or policy symbol missing, stale or disagreeing   -> no new orders this cycle; valuation still recorded
  * any other symbol missing / stale / disagreeing          -> that symbol is blocked from new orders
  * a stored split for a held symbol is applied to the ledger only when Tiingo reports the same split factor on the
    same date; otherwise trading halts until reviewed.
Independence: both feeds ultimately derive from the consolidated US tape. Agreement detects feed, transcription,
adjustment and stale-data errors; it cannot detect an error in the exchange print itself.
Licence: Tiingo values are compared in memory and discarded; only verdicts and relative differences are recorded.
"""
from __future__ import annotations

from datetime import date, timedelta

from ..providers import REGISTRY, ProviderUnavailable

INDEPENDENCE = ("Tiingo and Yahoo are separate vendors with separate pipelines, but both derive from the consolidated US "
                "tape: agreement catches feed, adjustment and staleness errors, not errors in the exchange print.")


def fetch(symbols: list[str], D: str, lookback_days: int = 10, provider=None) -> tuple[dict, list[str]]:
    """{symbol: rows} for the window ending at D; errors are returned, never raised (callers fail closed)"""
    prov = provider or REGISTRY["tiingo"]
    if not prov.available():
        return {}, [prov.missing()]
    from datetime import datetime, timezone
    fetch.meta = {"requests": 0, "started": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    start = (date.fromisoformat(D) - timedelta(days=lookback_days)).isoformat()
    out, errs = {}, []
    for s in symbols:
        try:
            fetch.meta["requests"] += 1
            out[s] = prov.daily(s, start, D)
        except ProviderUnavailable as e:
            errs.append(f"{s}: {e}")
            if "429" in str(e) or "403" in str(e) or "401" in str(e):
                errs.append("tiingo quota or authorisation failure: remaining symbols not requested")
                break
        except Exception as e:  # noqa: BLE001  network failures are data, not crashes
            errs.append(f"{s}: {type(e).__name__}")
    return out, errs


fetch.meta = {}


def auth_check(provider=None) -> dict:
    """one request to Tiingo's test endpoint; reports status only (the key is sent in a header and never printed)"""
    import requests
    prov = provider or REGISTRY["tiingo"]
    if not prov.available():
        return {"ok": False, "reason": "TIINGO_API_KEY not set"}
    try:
        r = requests.get(f"{prov.base_url}/api/test", headers={"Authorization": f"Token {prov._key()}"}, timeout=20)
        hdr = {k: v for k, v in r.headers.items() if "limit" in k.lower() or "remaining" in k.lower()}
        return {"ok": r.status_code == 200, "http_status": r.status_code, "rate_limit_headers": hdr,
                "documented_free_limits": "1,000 requests/day, 50/hour, 1 GB/month (Tiingo pricing page, Dec 2026)"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": type(e).__name__}


def compare(pb, D: str, symbols: list[str], rows: dict, errors: list[str], critical: set[str], cfg: dict) -> dict:
    sc = cfg["second_source"]
    per, blocked, halts = {}, [], []
    available = bool(rows) and not any("quota" in e or "TIINGO_API_KEY" in e for e in errors)
    for s in symbols:
        y = pb.close(s, D) if pb.last_date(s) == D else None
        t = next((r for r in reversed(rows.get(s) or []) if r["date"] == D), None)
        if y is None:
            st, diff = "yahoo_stale_or_missing", None
        elif not available:
            st, diff = "unavailable", None
        elif t is None or not t.get("close"):
            st, diff = ("tiingo_stale" if rows.get(s) else "tiingo_missing"), None
        else:
            diff = t["close"] / y - 1
            st = "disagree" if abs(diff) > sc["halt"] else "warn" if abs(diff) > sc["warn"] else "ok"
        per[s] = {"status": st, "rel_diff": None if diff is None else round(diff, 6), "yahoo_bar": pb.last_date(s),
                  "yahoo_retrieved_at": (pb.meta.get(s) or {}).get("retrieved_at"),
                  "tiingo_last_date": (rows.get(s) or [{}])[-1].get("date") if rows.get(s) else None}
        if st != "ok" and st != "warn":
            (halts.append if s in critical else blocked.append)(s)
    if not available and sc.get("required", True):
        halts_msg = [f"second price source unavailable ({'; '.join(errors[:2]) or 'no data'}): no new orders (fail-closed)"]
    else:
        halts_msg = [f"price check failed for held/policy {', '.join(sorted(halts))}: "
                     + ", ".join(f"{s} {per[s]['status']}" for s in sorted(halts)) + "; no new orders"] if halts else []
    summ = {}
    for v in per.values():
        summ[v["status"]] = summ.get(v["status"], 0) + 1
    diffs = [abs(v["rel_diff"]) for v in per.values() if v["rel_diff"] is not None]
    return {"provider": "tiingo", "market_date": D, "available": available, "errors": errors[:5], "symbols": per,
            "tiingo_requests": (getattr(fetch, "meta", {}) or {}).get("requests"), "tiingo_retrieved_at": (getattr(fetch, "meta", {}) or {}).get("started"),
            "summary": summ, "max_abs_diff": max(diffs) if diffs else None, "thresholds": {"warn": sc["warn"], "halt": sc["halt"]},
            "halts": halts_msg, "blocked": sorted(blocked), "independence": INDEPENDENCE,
            "licence": "Tiingo values compared in memory only; not stored or redistributed"}


def splits_to_apply(pb_splits: dict, held: dict, applied: set, rows: dict, D: str) -> tuple[list[dict], list[str]]:
    """stored (Yahoo) splits for held symbols, not yet in the ledger, confirmed by Tiingo's split factor"""
    out, halts = [], []
    for s in held:
        for d, ratio in pb_splits.get(s, []):
            if d > D or (s, d) in applied:
                continue
            t = next((r for r in rows.get(s) or [] if r["date"] == d), None)
            if t and abs(float(t.get("split_factor") or 1) - float(ratio)) < 1e-6 * max(1.0, float(ratio)):
                out.append({"symbol": s, "date": d, "ratio": float(ratio), "confirmed_by": "tiingo split factor"})
            else:
                halts.append(f"split {s} {d} x{ratio} not confirmed by the second source: trading stopped until reviewed")
    return out, halts
