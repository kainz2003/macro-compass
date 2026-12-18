"""Research-only 10-K text-change ("Lazy Prices", Cohen-Malloy-Nguyen 2020) features from EDGAR.

Cache: HIST_DIR/tenk/{cik}.pkl.gz = list of per-filing records. No raw text is kept, only:
  acc, form, filed (filingDate), accepted (acceptanceDateTime), words (total), and for each section in
  ("all", "1a", "7"): hashed word counts (uint32 hash -> count) and the set of hashed sentences.
Signals use only a filing's own acceptance date (+1 business day) and its predecessor 9-15 months earlier.
Similarity code follows the public replications (cosine on term frequencies, Jaccard on word sets, share of new
sentences); it is re-implemented here and run on the survivorship-free panel and its own filing dates.
"""
from __future__ import annotations

import gzip
import html
import logging
import pickle
import re
import zlib

import numpy as np

from . import store
from .filings import _get, submissions

log = logging.getLogger("compass")
DOC_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
FORMS = {"10-K", "10-K405", "10-KT"}
_TAG = re.compile(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)
_WORD = re.compile(r"[a-z]{2,}")
_SENT = re.compile(r"(?<=[.!?])\s+")
# section boundaries: the LAST "Item 1A. Risk Factors" heading before "Item 1B/2" (skips the table of contents)
_SEC = {"1a": (r"item\s*1a\.?\s*[\-–—:]?\s*risk\s+factors", r"item\s*(1b|2)\.?\s*[\-–—:]?\s*(unresolved|properties)"),
        "7": (r"item\s*7\.?\s*[\-–—:]?\s*management.s\s+discussion", r"item\s*(7a|8)\.?\s*[\-–—:]?\s*(quantitative|financial\s+statements)")}


def clean(raw: str) -> str:
    t = _TAG.sub(" ", raw)
    t = html.unescape(t).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def section(text: str, key: str) -> str:
    lo = text.lower()
    a, b = _SEC[key]
    best = ""
    for m in re.finditer(a, lo):
        e = re.search(b, lo[m.end():])
        seg = text[m.end(): m.end() + e.start()] if e else ""
        if len(seg) > len(best):                    # the real section is the longest heading-to-heading span
            best = seg
    return best


def encode(text: str) -> dict:
    words = _WORD.findall(text.lower())
    h = np.fromiter((zlib.crc32(w.encode()) for w in words), dtype=np.uint32, count=len(words))
    u, c = np.unique(h, return_counts=True)
    sents = {zlib.crc32(re.sub(r"[^a-z ]", "", s.lower()).strip().encode()) for s in _SENT.split(text) if len(s) > 40}
    return {"n": len(words), "h": u, "c": c.astype(np.uint32), "s": np.array(sorted(sents), dtype=np.uint32)}


def features(text: str) -> dict:
    return {"all": encode(text), "1a": encode(section(text, "1a")), "7": encode(section(text, "7"))}


def cosine(a: dict, b: dict) -> float:
    if not a["n"] or not b["n"]:
        return np.nan
    _, ia, ib = np.intersect1d(a["h"], b["h"], assume_unique=True, return_indices=True)
    num = float((a["c"][ia].astype(float) * b["c"][ib]).sum())
    return num / float(np.sqrt((a["c"].astype(float) ** 2).sum() * (b["c"].astype(float) ** 2).sum()))


def jaccard(a: dict, b: dict) -> float:
    if not a["n"] or not b["n"]:
        return np.nan
    i = len(np.intersect1d(a["h"], b["h"], assume_unique=True))
    return i / (len(a["h"]) + len(b["h"]) - i)


def new_sent_share(cur: dict, prev: dict) -> float:
    if not len(cur["s"]) or not len(prev["s"]):
        return np.nan
    return 1 - len(np.intersect1d(cur["s"], prev["s"], assume_unique=True)) / len(cur["s"])


def pair(cur: dict, prev: dict) -> dict:
    out = {}
    for k in ("all", "1a", "7"):
        a, b = cur[k], prev[k]
        out[f"cos_{k}"] = cosine(a, b)
        out[f"jac_{k}"] = jaccard(a, b)
        out[f"new_{k}"] = new_sent_share(a, b)
        out[f"dlen_{k}"] = np.log((a["n"] + 1) / (b["n"] + 1)) if a["n"] and b["n"] else np.nan
    return out


def path(cik: int):
    return store.path("tenk", f"{int(cik):010d}.pkl.gz")


def download(cik: int, session=None, since: str = "2007-01-01") -> dict:
    p = path(cik)
    have = pickle.load(gzip.open(p)) if p.exists() else []
    done = {r["acc"] for r in have}
    sub = submissions(cik, session)
    rows = [r for r in sub.get("rows", sub.get("filings", [])) if r.get("form") in FORMS and (r.get("filingDate") or "") >= since]
    new = 0
    for r in rows:
        if r["accessionNumber"] in done or not r.get("primaryDocument"):
            continue
        res = _get(DOC_URL.format(cik=int(cik), acc=r["accessionNumber"].replace("-", ""), doc=r["primaryDocument"]), session)
        if res is None or res.status_code != 200:
            have.append({"acc": r["accessionNumber"], "form": r["form"], "filed": r["filingDate"], "error": getattr(res, "status_code", None)})
            continue
        f = features(clean(res.text))
        have.append({"acc": r["accessionNumber"], "form": r["form"], "filed": r["filingDate"], "accepted": r.get("acceptanceDateTime"),
                     "words": f["all"]["n"], **f})
        new += 1
    p.parent.mkdir(parents=True, exist_ok=True)
    pickle.dump(have, gzip.open(p, "wb"))
    return {"filings": len(rows), "new": new}


def signals(recs: list) -> list[dict]:
    """per filing: change vs the latest earlier filing 9-15 months before (as in the replications)"""
    import pandas as pd
    ok = sorted([r for r in recs if "all" in r], key=lambda r: r["filed"])
    out = []
    for i, r in enumerate(ok):
        t = pd.Timestamp(r["filed"])
        prev = [q for q in ok[:i] if 270 <= (t - pd.Timestamp(q["filed"])).days <= 460]
        if not prev:
            continue
        out.append({"filed": r["filed"], "accepted": r.get("accepted"), **pair(r, prev[-1])})
    return out
