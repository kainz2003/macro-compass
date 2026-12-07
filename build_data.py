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

from compass import config, scoring, sources
from compass.scoring import num

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("compass")
OUT = Path(__file__).parent / "docs" / "data.json"


def price_tickers() -> list[str]:
    return sorted({c[3] for c in config.COUNTRIES} | {s[2] for s in config.SECTORS}
                  | {i[1] for i in config.INDUSTRIES} | {t for v in config.UNIVERSE.values() for t in v})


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
        imf, cli, fred, px, fund = mock_all()
        meta = {k: {"attempted_at": now, "retrieved_at": now}
                for k in ("imf", "oecd_cli", "fred", "prices", "fundamentals")}
        return imf, cli, fred, px, fund, meta
    from compass import fetchers as f
    meta: dict = {}
    imf = _timed(meta, "imf", f.fetch_imf)
    cli = _timed(meta, "oecd_cli", f.fetch_oecd_cli, meta=meta.setdefault("oecd_cli", {}))
    fred = _timed(meta, "fred", f.fetch_fred, meta=meta.setdefault("fred", {}))
    px = _timed(meta, "prices", f.fetch_prices, price_tickers())
    if skip_fund:
        fund = {}
        meta["fundamentals"] = {"attempted_at": None, "retrieved_at": None, "skipped": True}
    else:
        fund = _timed(meta, "fundamentals", f.fetch_fundamentals, stock_tickers())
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--skip-fundamentals", action="store_true")
    ap.add_argument("--year", type=int, default=None, help="forecast base year (default: current)")
    ap.add_argument("--out", type=Path, default=OUT, help="output path (default: docs/data.json)")
    a = ap.parse_args(argv)

    try:
        data = build(a)
        sources.write_atomic(data, a.out)
    except sources.ValidationError as e:
        log.error("validation failed, keeping previous %s: %s", a.out, e.errors)
        return 1
    except Exception:  # noqa: BLE001 - any build failure must leave the last good file in place
        log.exception("build failed, keeping previous %s", a.out)
        return 1
    m = data["meta"]
    log.info("wrote %s (%.0f KB) coverage=%s", a.out, a.out.stat().st_size / 1024, m["coverage"])
    for k, v in m["sources"].items():
        log.info("source %-12s %-8s %s/%s valid (%s%%) freshness=%s missing=%s", k, v["status"], v["valid"],
                 v["requested"], v["coverage_pct"], v["freshness"]["status"], v["missing"][:10])
    return 0


def build(a) -> dict:
    imf, cli, fred, px, fund, fetch_meta = gather(a.demo, a.skip_fundamentals)
    now = datetime.now(timezone.utc)
    year = a.year or now.year

    macro_rows, us_ctx = scoring.us_macro(fred)
    cdf, regime = scoring.score_countries(imf["data"], cli, px, us_ctx, year)
    sdf = scoring.score_sectors(px, regime["global_tilts"])
    idf = scoring.score_industries(px, regime["global_tilts"], regime["global_infl_dir"])
    kdf = scoring.score_stocks(px, fund, regime["global_tilts"])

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
    for c in data["countries"]:
        if isinstance(c.get("tilts"), dict):
            c["tilts"] = {k: num(v) for k, v in c["tilts"].items()}
    data["regime"]["global_tilts"] = {k: num(v) for k, v in data["regime"]["global_tilts"].items()}
    return data


if __name__ == "__main__":
    sys.exit(main())
