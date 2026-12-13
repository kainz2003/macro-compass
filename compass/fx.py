"""Currency conversion from the stored daily FX bars (docs/market/prices/{CCY}USD_X.json, Yahoo, end-of-day).

Provider fundamentals are reported in the company's financial (reporting) currency while price and market value are in the
quote currency (e.g. TSMC: TWD statements, USD ADR quote). Any ratio mixing the two must be converted first; when no
rate is stored the ratio is unavailable, never computed in mixed units.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DOCS = Path("docs")


@lru_cache(maxsize=64)
def _usd_per(ccy: str, docs: str) -> tuple[float, str] | None:
    if ccy == "USD":
        return 1.0, None
    p = Path(docs) / "market/prices" / f"{ccy}USD_X.json"
    try:
        bars = [b for b in json.loads(p.read_text())["bars"] if b[4]]
        return (float(bars[-1][4]), bars[-1][0]) if bars else None
    except (OSError, ValueError, KeyError):
        return None


def rate(from_ccy: str | None, to_ccy: str | None, docs: Path | None = None) -> dict | None:
    """units of to_ccy per unit of from_ccy, with its date and source; None if either currency is unknown or unstored"""
    if not from_ccy or not to_ccy:
        return None
    if from_ccy == to_ccy:
        return {"rate": 1.0, "date": None, "pair": f"{from_ccy}/{to_ccy}", "source": "same currency"}
    a, b = _usd_per(from_ccy.upper(), str(docs or DOCS)), _usd_per(to_ccy.upper(), str(docs or DOCS))
    if not a or not b:
        return None
    return {"rate": a[0] / b[0], "date": a[1] or b[1], "pair": f"{from_ccy}/{to_ccy}", "source": "Yahoo FX daily close (end-of-day)"}
