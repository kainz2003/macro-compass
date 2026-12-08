"""Model versioning and the frozen prospective paper portfolio.

model_info()   version, effective date and a hash of every production weight set (in data.meta and snapshots),
               so any change to weights without a version bump is visible.
paper ledger   docs/history/paper.json: one entry per calendar month (first published run of the month) holding
               the default model portfolio exactly as published, the model version and a SHA-256 hash chain.
               Entries are only ever appended; an existing entry is never rewritten, and a broken chain stops
               further appends instead of repairing history.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import pandas as pd

from . import config
from .history import read_json, write_json_atomic

log = logging.getLogger("compass")
GENESIS = "0" * 64


def weights_hash() -> str:
    w = {"country": config.COUNTRY_WEIGHTS, "sector": config.SECTOR_WEIGHTS, "industry": config.INDUSTRY_WEIGHTS,
         "stock": config.STOCK_WEIGHTS, "recommend": config.RECOMMEND, "portfolio": config.PORTFOLIO}
    return hashlib.sha256(json.dumps(w, sort_keys=True, default=str).encode()).hexdigest()[:16]


def model_info() -> dict:
    m = config.MODEL
    return {"version": m["version"], "effective": m["effective"], "weights_hash": weights_hash(),
            "auto_apply_research": m["auto_apply_research"], "changelog": m["changelog"]}


def _entry_hash(e: dict) -> str:
    body = {k: v for k, v in e.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def verify(ledger: dict) -> tuple[bool, str | None]:
    prev = GENESIS
    for i, e in enumerate(ledger.get("entries", [])):
        if e.get("prev") != prev or e.get("hash") != _entry_hash(e):
            return False, f"entry {i} ({e.get('month')}) fails the hash chain"
        prev = e["hash"]
    return True, None


def append_paper(data: dict, path: Path, portfolio: dict | None = None, name: str | None = None, version: str | None = None) -> dict:
    """Record this month's paper portfolio once. Returns a status dict; never modifies existing entries.
    Default: the production portfolio named in config.MODEL. Research models pass their own portfolio, name and version."""
    path = Path(path)
    led = read_json(path, {"schema": 1, "entries": [],
                           "note": "Frozen prospective paper portfolio. Append-only; each entry hashes the previous one."})
    ok, err = verify(led)
    if not ok:
        log.error("paper ledger: %s; not appending", err)
        return {"appended": False, "error": err}
    day = data["meta"]["generated"][:10]
    month = day[:7]
    if any(e["month"] == month for e in led["entries"]):
        return {"appended": False, "reason": f"{month} already recorded"}
    if led["entries"] and month < led["entries"][-1]["month"]:
        return {"appended": False, "reason": "date earlier than the last entry"}
    name = name or config.MODEL["paper"]["portfolio"]
    pf = portfolio if portfolio is not None else ((data.get("portfolio") or {}).get("portfolios") or {}).get(name)
    if not pf:
        return {"appended": False, "reason": f"portfolio {name} not in this run"}
    e = {"month": month, "date": day, "generated": data["meta"]["generated"], "price_asof": data["meta"].get("price_asof"),
         "model_version": version or config.MODEL["version"], "weights_hash": weights_hash(), "portfolio": name,
         "weights": {p["proxy"]: p["weight"] for p in pf["positions"]}, "cash": pf["cash"],
         "prev": led["entries"][-1]["hash"] if led["entries"] else GENESIS}
    e["hash"] = _entry_hash(e)
    led["entries"].append(e)
    write_json_atomic(path, led)
    return {"appended": True, "month": month, "entries": len(led["entries"])}


def paper_track(px: pd.DataFrame, path: Path, rf_daily=None) -> dict:
    """Replay the ledger with the backtest's execution rules (trade at the first close after the record date)."""
    from .backtest import metrics, simulate
    led = read_json(Path(path), {"entries": []})
    ok, err = verify(led)
    ents = led.get("entries", [])
    if not ents:
        return {"entries": 0, "verified": ok, "note": "no paper entries yet"}
    res = simulate(px, [(e["date"], e["weights"], {"model_version": e["model_version"]}) for e in ents], rf_daily)
    return {"entries": len(ents), "first": ents[0]["date"], "verified": ok, "error": err,
            "dates": res["dates"], "nav": res["nav"], "periods": res["periods"],
            "metrics": metrics(res["nav"], res["dates"]) if len(res["nav"]) > 1 else {},
            "note": "Prospective record: weights were frozen when published and cannot be revised."}
