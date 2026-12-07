"""Build docs/data.json for the Macro Compass dashboard.

    python build_data.py            # live: IMF, OECD (DBnomics fallback), FRED, Yahoo Finance
    python build_data.py --demo     # synthetic data, no network (UI and pipeline test)
    python build_data.py --skip-fundamentals   # faster live run (stocks scored without quality/value/analyst)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from compass import config, scoring
from compass.scoring import num

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("compass")
OUT = Path(__file__).parent / "docs" / "data.json"


def gather(demo: bool, skip_fund: bool):
    if demo:
        from tests.mock_data import mock_all
        return mock_all()
    from compass import fetchers as f
    imf = f.fetch_imf()
    cli = f.fetch_oecd_cli()
    fred = f.fetch_fred()
    tickers = sorted({c[3] for c in config.COUNTRIES} | {s[2] for s in config.SECTORS}
                     | {i[1] for i in config.INDUSTRIES} | {t for v in config.UNIVERSE.values() for t in v})
    px = f.fetch_prices(tickers)
    stock_ticks = sorted({t for v in config.UNIVERSE.values() for t in v})
    fund = {} if skip_fund else f.fetch_fundamentals(stock_ticks)
    return imf, cli, fred, px, fund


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
    a = ap.parse_args(argv)

    imf, cli, fred, px, fund = gather(a.demo, a.skip_fundamentals)
    year = a.year or datetime.now(timezone.utc).year

    macro_rows, us_ctx = scoring.us_macro(fred)
    cdf, regime = scoring.score_countries(imf["data"], cli, px, us_ctx, year)
    sdf = scoring.score_sectors(px, regime["global_tilts"])
    idf = scoring.score_industries(px, regime["global_tilts"], regime["global_infl_dir"])
    kdf = scoring.score_stocks(px, fund, regime["global_tilts"])

    coverage = {
        "imf": {k: len(v) for k, v in imf["data"].items()},
        "oecd_cli": len(cli), "fred": len(fred), "prices": int(px.shape[1]),
        "fundamentals": len(fund),
    }
    # Refuse to overwrite a good file with an empty one (e.g. every API down at once).
    if not a.demo and (coverage["prices"] < 50 or not imf["data"]):
        log.error("coverage too thin, keeping previous data.json: %s", coverage)
        return 1

    cdf = cdf.sort_values("score", ascending=False)
    data = {
        "meta": {
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
            "demo": a.demo,
            "year": year,
            "imf_vintage": imf.get("vintage"),
            "price_asof": str(px.index[-1].date()) if len(px) else None,
            "coverage": coverage,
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
    # tilts dicts -> rounded
    for c in data["countries"]:
        if isinstance(c.get("tilts"), dict):
            c["tilts"] = {k: num(v) for k, v in c["tilts"].items()}
    data["regime"]["global_tilts"] = {k: num(v) for k, v in data["regime"]["global_tilts"].items()}

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False))
    log.info("wrote %s (%.0f KB) coverage=%s", OUT, OUT.stat().st_size / 1024, coverage)
    return 0


if __name__ == "__main__":
    sys.exit(main())
