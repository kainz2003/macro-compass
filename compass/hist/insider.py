"""Insider open-market trading from the SEC Form 3/4/5 quarterly data sets (research only).

Point in time: every trade is usable only from the day AFTER its FILING_DATE (Form 4 is due within two business days of
the trade; late filers are therefore counted late, never early). Only non-derivative open-market purchases (code P)
and sales (code S) are kept; grants, option exercises (M), tax withholding (F) and gifts are excluded.
Raw zips are deleted after parsing; the slim extract (one row per transaction) is cached in HIST_DIR/insider/.

Pre-registered signals at month end t for each issuer (CIK chain mapped to Johnbrick labels):
  cluster_buy   number of DISTINCT insiders with open-market purchases filed in the 90 days before t (>= 2 = cluster)
  net_buyers    distinct buyers minus distinct sellers over 180 days
  officer_buy   distinct officers/directors buying over 90 days, excluding 10% owners only
  buy_value     purchase value over 90 days / market cap
"""
from __future__ import annotations

import csv
import io
import re
import time
import zipfile

import numpy as np
import pandas as pd

from . import store

PAGE = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"


def links() -> list[str]:
    import requests
    from .ciks import sec_headers
    html = requests.get(PAGE, headers=sec_headers(), timeout=60).text
    out = {}
    for h in re.findall(r'href="([^"]+form345\.zip)"', html):
        q = re.search(r"(\d{4}q\d)", h)[1]
        out.setdefault(q, h if h.startswith("http") else "https://www.sec.gov" + h)
    return [out[k] for k in sorted(out)]


def parse(zbytes: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        names = {n.upper().rsplit("/", 1)[-1]: n for n in z.namelist()}
        rd = lambda n: csv.DictReader(io.TextIOWrapper(z.open(names[n]), "utf-8", errors="replace"), delimiter="\t")  # noqa: E731
        sub = {r["ACCESSION_NUMBER"]: (r.get("FILING_DATE"), r.get("ISSUERCIK"), r.get("ISSUERTRADINGSYMBOL"))
               for r in rd("SUBMISSION.TSV")}
        own = {}
        for r in rd("REPORTINGOWNER.TSV"):
            own.setdefault(r["ACCESSION_NUMBER"], []).append((r.get("RPTOWNERCIK"), (r.get("RPTOWNER_RELATIONSHIP") or "")))
        rows = []
        for r in rd("NONDERIV_TRANS.TSV"):
            c = r.get("TRANS_CODE")
            if c not in ("P", "S"):
                continue
            a = r["ACCESSION_NUMBER"]
            fd, cik, tk = sub.get(a, (None, None, None))
            for ocik, rel in own.get(a, [(None, "")]):
                rows.append((a, fd, cik, tk, ocik, rel, c, r.get("TRANS_DATE"), r.get("TRANS_SHARES"), r.get("TRANS_PRICEPERSHARE")))
    df = pd.DataFrame(rows, columns=["accession", "filed", "issuer_cik", "ticker", "owner_cik", "relationship", "code",
                                     "trans_date", "shares", "price"])
    df["filed"] = pd.to_datetime(df["filed"], format="mixed", errors="coerce", dayfirst=False)
    df["trans_date"] = pd.to_datetime(df["trans_date"], format="mixed", errors="coerce")
    for k in ("shares", "price"):
        df[k] = pd.to_numeric(df[k], errors="coerce")
    df["issuer_cik"] = pd.to_numeric(df["issuer_cik"], errors="coerce")
    return df


def download(first: str = "2008q1", pause: float = 0.5) -> list[str]:
    import requests
    from .ciks import sec_headers
    done = []
    for u in links():
        q = re.search(r"(\d{4}q\d)", u)[1]
        if q < first:
            continue
        p = store.path("insider", f"{q}.pkl.gz")
        if p.exists():
            done.append(q)
            continue
        for i in range(3):
            try:
                r = requests.get(u, headers=sec_headers(), timeout=600)
                if r.status_code == 200:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    parse(r.content).to_pickle(p)
                    done.append(q)
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(5 * (i + 1))
        time.sleep(pause)
    return done


def load() -> pd.DataFrame:
    fs = sorted(store.path("insider", "x").parent.glob("*.pkl.gz"))
    df = pd.concat([pd.read_pickle(f) for f in fs], ignore_index=True)
    df = df.dropna(subset=["filed", "issuer_cik"]).drop_duplicates(["accession", "owner_cik", "code", "trans_date", "shares", "price"])
    df["value"] = df["shares"] * df["price"]
    rel = df["relationship"].str.lower()
    df["insider_role"] = rel.str.contains("director|officer")        # not only a 10% owner
    return df


def signals(df: pd.DataFrame, cmap: dict, labels: list[str], me: pd.DatetimeIndex, mcap: pd.DataFrame | None = None) -> dict:
    """month-end panels (labels x dates); only filings dated strictly before t"""
    cik2lab: dict = {}
    for l, v in cmap.items():
        if l not in labels:
            continue
        for c in [x["cik"] for x in v.get("predecessors", [])] + ([v["cik"]] if v.get("cik") else []):
            cik2lab.setdefault(int(c), []).append(l)
    d = df[df["issuer_cik"].isin(cik2lab)].copy()
    d = d[(d["value"].fillna(0) >= 0)]
    out = {k: pd.DataFrame(np.nan, index=me, columns=labels) for k in ("cluster_buy", "net_buyers", "officer_buy", "buy_value")}
    g = {c: x for c, x in d.groupby("issuer_cik")}
    for c, labs in cik2lab.items():
        x = g.get(c)
        if x is None:
            for l in labs:
                for k in out:
                    out[k][l] = 0.0                                    # no Form 4 P/S filings at all = no insider trades
            continue
        f = x["filed"].values
        for t in me:
            w90 = (f < np.datetime64(t)) & (f >= np.datetime64(t - pd.Timedelta(days=90)))
            w180 = (f < np.datetime64(t)) & (f >= np.datetime64(t - pd.Timedelta(days=180)))
            b90 = x[w90 & (x["code"] == "P").values]
            b180, s180 = x[w180 & (x["code"] == "P").values], x[w180 & (x["code"] == "S").values]
            vals = (b90["owner_cik"].nunique(), b180["owner_cik"].nunique() - s180["owner_cik"].nunique(),
                    b90.loc[b90["insider_role"], "owner_cik"].nunique(), b90["value"].sum())
            for l in labs:
                out["cluster_buy"].at[t, l], out["net_buyers"].at[t, l], out["officer_buy"].at[t, l] = vals[:3]
                out["buy_value"].at[t, l] = vals[3]
    if mcap is not None:
        out["buy_value"] = out["buy_value"] / mcap.reindex_like(out["buy_value"])
    return out


def event_test(flag: pd.DataFrame, lab: pd.DataFrame, start: str, h: int, min_events: int = 3) -> dict:
    """each month: mean label of flagged stocks minus the mean of all stocks; NW t over months with >= min_events"""
    from . import study as ST
    rows = []
    for t in flag.loc[start:].index:
        f, y = flag.loc[t], lab.loc[t]
        ok = f.notna() & y.notna()
        e = y[ok & (f > 0)]
        if len(e) >= min_events:
            rows.append((t, e.mean() - y[ok].mean(), len(e), (e > y[ok].median()).mean()))
    if not rows:
        return {"months": 0}
    D = pd.DataFrame(rows, columns=["t", "ex", "n", "beat_median"]).set_index("t")
    return {"months": len(D), "avg_events": float(D["n"].mean()), "excess_mean": float(D["ex"].mean()),
            "nw_t": ST.nw_t(D["ex"], max(h - 1, 1)), "share_beating_median": float(D["beat_median"].mean()),
            "first_half": float(D["ex"].iloc[: len(D) // 2].mean()), "second_half": float(D["ex"].iloc[len(D) // 2:].mean())}
