"""Autopilot configuration: universe, policy portfolio, benchmarks, costs, risk limits and capital.

Every value can be overridden in `autopilot.json` at the repository root (only the keys present are replaced), so the
starting capital, limits and benchmark are editable without code changes. Changing a rule is recorded in the ledger as
a config change with its hash: performance is never recomputed under new rules.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

VERSION = "autopilot-1.0.0"

# symbol: (asset class, region / sleeve label, currency exposure, sector or None)
UNIVERSE = {
    "SPY": ("equity", "United States", "USD", None), "VGK": ("equity", "Europe", "EUR", None), "EWU": ("equity", "United Kingdom", "GBP", None),
    "EWJ": ("equity", "Japan", "JPY", None), "EWC": ("equity", "Canada", "CAD", None), "MCHI": ("equity", "China", "CNY", None),
    "EEM": ("equity", "Emerging markets", "EM", None),
    "XLK": ("equity", "United States", "USD", "Technology"), "XLF": ("equity", "United States", "USD", "Financials"),
    "XLE": ("equity", "United States", "USD", "Energy"), "XLV": ("equity", "United States", "USD", "Health care"),
    "XLI": ("equity", "United States", "USD", "Industrials"), "XLY": ("equity", "United States", "USD", "Consumer discretionary"),
    "XLP": ("equity", "United States", "USD", "Consumer staples"), "XLU": ("equity", "United States", "USD", "Utilities"),
    "XLB": ("equity", "United States", "USD", "Materials"), "XLRE": ("equity", "United States", "USD", "Real estate"),
    "XLC": ("equity", "United States", "USD", "Communication"),
    "IEF": ("government bonds", "United States", "USD", None), "TLT": ("government bonds", "United States", "USD", None),
    "TIP": ("government bonds", "United States", "USD", None), "SHY": ("cash", "United States", "USD", None),
    "LQD": ("credit", "United States", "USD", None), "HYG": ("credit", "United States", "USD", None),
    "GLD": ("commodities", "Global", "USD", None), "DBC": ("commodities", "Global", "USD", None), "UUP": ("currency", "United States", "USD", None),
}

DEFAULTS = {
    "starting_capital": 1_000_000.0,
    "paused": False,                          # manual stop: no new orders; valuation and the daily report continue
    "base_currency": "USD",
    "start_date": None,                       # first cycle date; None = the first scheduled run
    # passive policy portfolio: the strategic core, and the benchmark that isolates active decisions
    "policy": {"SPY": 0.40, "VGK": 0.06, "EWU": 0.03, "EWJ": 0.04, "EWC": 0.02, "EEM": 0.05,
               "IEF": 0.12, "TIP": 0.05, "LQD": 0.05, "HYG": 0.03, "GLD": 0.05, "DBC": 0.03, "SHY": 0.07},
    "benchmarks": {"primary": "ACWI", "others": {"policy": "passive policy portfolio", "60/40": {"ACWI": 0.6, "AGG": 0.4}, "SPY": "SPY"}},
    "costs": {"half_spread_bps": {"equity": 2.0, "government bonds": 1.0, "cash": 1.0, "credit": 3.0, "commodities": 4.0, "currency": 4.0},
              "slippage_bps": 3.0, "impact_k": 1.0, "commission_per_share": 0.005, "commission_min": 1.0},
    "limits": {
        "max_position": 0.45,
        "max_position_narrow": 0.15,
        "max_sector": 0.15,
        "max_country_non_us": 0.15,
        "max_currency_non_base": 0.40,
        "max_leverage": 1.0,
        "max_portfolio_vol": 0.15,
        "target_portfolio_vol": 0.11,
        "max_drawdown": 0.20,
        "derisk_drawdown": 0.12,
        "max_daily_turnover": 0.25,
        "max_daily_trades": 10,
        "max_daily_cost": 0.0015,
        "min_cash": 0.01,
        "max_order_adv_share": 0.01,
        "allow_short": False,
        "max_short": 0.0,
        "stale_days": 4,
        "price_disagreement": 0.03,
        "max_pending_sessions": 3,
    },
    # second, cross-checking price source (Tiingo); `required` = fail closed when it is unavailable
    "second_source": {"provider": "tiingo", "required": True, "warn": 0.005, "halt": 0.02, "lookback_days": 10},
    # scheduled operation: consecutive failed or halted scheduled cycles before an automatic pause (manual resume needed)
    "schedule": {"auto_pause_after": 3, "evidence_days": 20},
    "active": {"tilt_budget": 0.20,            # max sum of |active weights| from validated signals
               "research_budget": 0.06,        # unvalidated research sleeve (live out-of-sample evidence), labelled
               "max_tilt_per_asset": 0.04, "band_abs": 0.01, "band_rel": 0.20, "cost_multiple": 2.0, "horizon_days": 21,
               "prior_ic_sd": 0.05,            # prior on a signal's information coefficient (Bayesian shrinkage to zero)
               "underperf_ir_halve": -1.0, "underperf_ir_stop": -1.5, "underperf_min_days": 126},
}


def kill_switch() -> bool:
    """manual kill switch: repository variable AUTOPILOT_KILL_SWITCH passed to the workflow ("1", "true", "on")"""
    import os
    return os.environ.get("AUTOPILOT_KILL_SWITCH", "").strip().lower() in ("1", "true", "on", "yes")


def load(root: Path | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    p = Path(root or ".") / "autopilot.json"
    if p.exists():
        over = json.loads(p.read_text())
        for k, v in over.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k] = {**cfg[k], **v}
            else:
                cfg[k] = v
    cfg["hash"] = hashlib.sha256(json.dumps({k: v for k, v in cfg.items() if k != "hash"}, sort_keys=True).encode()).hexdigest()[:16]
    return cfg


def symbols(cfg: dict) -> list[str]:
    b = cfg["benchmarks"]
    extra = [b["primary"]] + [s for v in b["others"].values() if isinstance(v, dict) for s in v] + [v for v in b["others"].values() if isinstance(v, str) and v in UNIVERSE]
    return list(dict.fromkeys(list(UNIVERSE) + extra + ["AGG", "ACWI"]))