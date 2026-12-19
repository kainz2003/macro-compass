"""Prospective, immutable daily archive (research only; nothing here is evidence until >= 12 months are archived).

Each pull is written once as HIST_DIR/archive/<source>/<YYYY-MM-DD>/<source>_<UTC stamp>.<ext>.gz with mode 0444;
an existing file is never overwritten (a re-pull gets a new stamp). Every write appends a line to
archive/MANIFEST.jsonl: source, url(s), UTC pull time, bytes, sha256, rows.

Sources (all keyless):
  symbols   Nasdaq Trader symbol directories (nasdaqlisted.txt, otherlisted.txt): every exchange-listed US name
  prices    Yahoo chart v8, range=5d, per symbol: daily OHLC + volume (survivor source; archived daily so dead
            names keep their path from now on)
  shares    SEC XBRL frames dei:EntityCommonStockSharesOutstanding for the current calendar quarter (instant)
  delist    EDGAR daily form index, filtered to Forms 25, 25-NSE, 15-12B, 15-12G, 15-15D
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import io
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import store

DELIST_FORMS = ("25", "25-NSE", "15-12B", "15-12G", "15-15D")


def root() -> Path:
    return store.root() / "archive"


def _get(url: str, ua: str | None = None, timeout: int = 30) -> bytes | None:
    h = {"User-Agent": ua or os.environ.get("SEC_USER_AGENT", "macro-compass-research/0.1")}
    for k in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout).read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            time.sleep(2 * (k + 1))
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def write(source: str, data: bytes, ext: str, urls, rows: int | None = None, now: dt.datetime | None = None) -> Path:
    """immutable write + manifest line; never overwrites"""
    now = now or dt.datetime.now(dt.timezone.utc)
    d = root() / source / now.strftime("%Y-%m-%d")
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{source}_{now.strftime('%Y%m%dT%H%M%S%fZ')}.{ext}.gz"
    if p.exists():
        raise FileExistsError(p)
    with open(p, "xb") as f:
        f.write(gzip.compress(data))
    os.chmod(p, 0o444)
    line = {"source": source, "path": str(p.relative_to(root())), "urls": urls if isinstance(urls, list) else [urls],
            "pulled_utc": now.isoformat(), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "rows": rows}
    with open(root() / "MANIFEST.jsonl", "a") as f:
        f.write(json.dumps(line) + "\n")
    return p


def pull_symbols() -> list[str]:
    urls = ["https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
            "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"]
    raw = [_get(u, ua="Mozilla/5.0") for u in urls]
    if any(r is None for r in raw):
        raise RuntimeError("symbol directory unavailable")
    blob = b"\n#####\n".join(raw)
    syms = []
    for r, col in zip(raw, ("Symbol", "ACT Symbol")):
        lines = r.decode("latin-1").splitlines()
        hdr = lines[0].split("|")
        i, te, et = hdr.index(col), hdr.index("Test Issue"), (hdr.index("ETF") if "ETF" in hdr else None)
        for ln in lines[1:]:
            f = ln.split("|")
            if len(f) == len(hdr) and f[te] == "N" and not (et is not None and f[et] == "Y"):
                syms.append(f[i])
    write("symbols", blob, "txt", urls, rows=len(syms))
    return syms


def pull_prices(symbols: list[str], workers: int = 4, pause: float = 0.25) -> dict:
    def one(s):
        b = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s.replace('.', '-')}?range=5d&interval=1d",
                 ua="Mozilla/5.0")
        time.sleep(pause)
        return s, (json.loads(b) if b else None)
    with ThreadPoolExecutor(workers) as ex:
        res = dict(ex.map(one, symbols))
    ok = {s: v for s, v in res.items() if v}
    failed = sorted(s for s, v in res.items() if not v)
    write("prices", json.dumps(ok).encode(), "json", "query1.finance.yahoo.com/v8/finance/chart/<sym>?range=5d",
          rows=len(ok))
    write("failed", "\n".join(failed).encode(), "txt", "prices pull: symbols with no response", rows=len(failed))
    return {"requested": len(symbols), "ok": len(ok), "failed": len(failed)}


def pull_shares(today: dt.date | None = None) -> int:
    today = today or dt.date.today()
    q = (today.month - 1) // 3 + 1
    rows = 0
    for y, qq in ((today.year, q), ((today.year, q - 1) if q > 1 else (today.year - 1, 4))):
        u = f"https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY{y}Q{qq}I.json"
        b = _get(u)
        if b:
            n = len(json.loads(b).get("data", []))
            write("shares", b, "json", u, rows=n)
            rows += n
    return rows


def pull_delist(day: dt.date) -> int:
    q = (day.month - 1) // 3 + 1
    u = f"https://www.sec.gov/Archives/edgar/daily-index/{day.year}/QTR{q}/form.{day.strftime('%Y%m%d')}.idx"
    b = _get(u)
    if b is None:
        return -1                                     # no index that day (weekend/holiday or not yet published)
    keep = [ln for ln in b.decode("latin-1").splitlines() if ln.split(" ")[0] in DELIST_FORMS]
    write("delist", ("\n".join(keep)).encode(), "txt", u, rows=len(keep))
    return len(keep)


def storage_by_month() -> dict:
    out = {}
    for p in root().rglob("*.gz"):
        m = p.parent.name[:7]
        out[m] = out.get(m, 0) + p.stat().st_size
    return out


def _cik_tickers() -> dict:
    b = _get("https://www.sec.gov/files/company_tickers.json")
    if not b:
        return {}
    write("cik_tickers", b, "json", "https://www.sec.gov/files/company_tickers.json")
    out = {}
    for v in json.loads(b).values():
        out.setdefault(int(v["cik_str"]), []).append(v["ticker"])
    return out


def _archived_bars(ticker: str) -> list[str]:
    days = set()
    for p in sorted((root() / "prices").rglob("*.json.gz")):
        d = json.loads(gzip.decompress(p.read_bytes())).get(ticker)
        if d and d.get("chart", {}).get("result"):
            for ts in d["chart"]["result"][0].get("timestamp") or []:
                days.add(dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d"))
    return sorted(days)


def check_form25(today: dt.date, tickers_by_cik: dict) -> list[dict]:
    """for each archived Form 25/25-NSE whose effective date (filing + 10 calendar days) is at least 5 business
    days before `today`: does the archive hold a price bar on or after the filing date? (final price captured)"""
    out, seen = [], set()
    for p in sorted((root() / "delist").rglob("*.txt.gz")):
        for ln in gzip.decompress(p.read_bytes()).decode("latin-1").splitlines():
            f = ln.split()
            if not f or f[0] not in ("25", "25-NSE"):
                continue
            try:
                cik, filed = int(f[-3]), dt.datetime.strptime(f[-2], "%Y%m%d").date()
            except (ValueError, IndexError):
                continue
            if (cik, filed) in seen:
                continue
            seen.add((cik, filed))
            eff = filed + dt.timedelta(days=10)
            if sum(1 for k in range((today - eff).days) if (eff + dt.timedelta(days=k + 1)).weekday() < 5) < 5:
                continue
            tks = tickers_by_cik.get(cik, [])
            bars = sorted({b for t in tks for b in _archived_bars(t)})
            after = [b for b in bars if b >= filed.isoformat()]
            out.append({"cik": cik, "form": f[0], "filed": filed.isoformat(), "effective_est": eff.isoformat(),
                        "tickers": tks, "last_archived_bar": after[-1] if after else None,
                        "final_price_captured": bool(after) and after[-1] >= (eff - dt.timedelta(days=3)).isoformat()})
    return out


def daily(today: dt.date | None = None) -> dict:
    today = today or dt.datetime.now(dt.timezone.utc).date()
    syms = pull_symbols()
    pr = pull_prices(syms)
    sh = pull_shares(today)
    dl = {str(today - dt.timedelta(days=k)): pull_delist(today - dt.timedelta(days=k)) for k in (1, 2, 3)}
    chk = check_form25(today, _cik_tickers())
    write("form25_check", json.dumps(chk).encode(), "json", "derived from archive", rows=len(chk))
    return {"date": str(today), "symbols": len(syms), **pr, "shares_rows": sh, "delist": dl,
            "form25_checked": len(chk), "form25_final_price": sum(c["final_price_captured"] for c in chk),
            "storage_bytes_by_month": storage_by_month(),
            "coverage_gap": "OTC/Pink names are not in the Nasdaq Trader directories and are NOT archived"}


# ------------------------------------------------------------------ parquet + B2 (daily sink)
DATASETS = ("symbols", "prices", "shares", "delist", "failed", "form25_check")


def _latest(source: str, day: dt.date) -> tuple[bytes, str] | None:
    fs = sorted((root() / source / day.isoformat()).glob("*.gz"))
    return (gzip.decompress(fs[-1].read_bytes()), fs[-1].name) if fs else None


def to_frame(source: str, raw: bytes, pulled: str):
    import pandas as pd
    if source == "prices":
        rows = []
        for s, d in json.loads(raw).items():
            r = (d.get("chart", {}).get("result") or [None])[0]
            if not r or not r.get("timestamp"):
                continue
            q = r["indicators"]["quote"][0]
            for i, ts in enumerate(r["timestamp"]):
                rows.append((s, dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat(), q["open"][i],
                             q["high"][i], q["low"][i], q["close"][i], q["volume"][i]))
        df = pd.DataFrame(rows, columns=["symbol", "date", "open", "high", "low", "close", "volume"])
    elif source == "shares":
        df = pd.DataFrame(json.loads(raw).get("data", []))
    elif source == "form25_check":
        df = pd.DataFrame(json.loads(raw)).astype(str)
    else:
        df = pd.DataFrame({"line": raw.decode("latin-1").splitlines()})
    df["pulled_file"] = pulled
    return df


def sink_b2(day: dt.date, auth: dict | None = None) -> dict:
    """convert the day's latest raw pull of each dataset to parquet, upload, then upload the manifest"""
    from . import b2
    auth = b2.authorize() if auth is None else auth
    ym, man = day.strftime("%Y/%m"), {"date": day.isoformat(), "objects": []}
    for ds in DATASETS:
        got = _latest(ds, day)
        if got is None:
            continue
        buf = io.BytesIO()
        to_frame(ds, *got).to_parquet(buf, index=False)
        man["objects"].append({**b2.upload(auth, f"{ds}/{ym}/{day.isoformat()}.parquet", buf.getvalue()),
                               "source_file": got[1]})
    mb = json.dumps(man, indent=1).encode()
    b2.upload(auth, f"manifest/{ym}/{day.isoformat()}.json", mb, "application/json")
    man["manifest_sha256"] = hashlib.sha256(mb).hexdigest()
    return man


def restore_test(day: dt.date, auth: dict | None = None) -> dict:
    """download the day's manifest and every object; verify sha256"""
    from . import b2
    auth = b2.authorize() if auth is None else auth
    man = json.loads(b2.download(auth, f"manifest/{day.strftime('%Y/%m')}/{day.isoformat()}.json"))
    bad = [o["key"] for o in man["objects"] if hashlib.sha256(b2.download(auth, o["key"])).hexdigest() != o["sha256"]]
    return {"date": day.isoformat(), "objects": len(man["objects"]), "checksum_failures": bad}


def prev_weekday(d: dt.date) -> dt.date:
    d -= dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


if __name__ == "__main__":
    import sys
    today = dt.datetime.now(dt.timezone.utc).date()
    rep = daily(today)
    if "--b2" in sys.argv:
        from . import b2
        auth = b2.authorize()
        man = sink_b2(today, auth)
        rep["b2_objects"] = [(o["key"], o["sha256"][:16], o["bytes"]) for o in man["objects"]]
        try:
            rep["restore_test"] = restore_test(prev_weekday(today), auth)
        except Exception as e:  # first day has nothing to restore
            rep["restore_test"] = {"date": prev_weekday(today).isoformat(), "error": type(e).__name__}
    print(json.dumps(rep, default=str))
