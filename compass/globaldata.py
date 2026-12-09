"""Global research layer: the 30-economy registry, the ~1,000-company allocation plan, accounting/currency
normalisation, the macro indicator catalogue, layered macro regimes from point-in-time inputs, an append-only vintage
archive, out-of-sample leading-indicator tests and the coverage report.

Research side only. Production `config.COUNTRIES` (20 economies) and every production score are untouched.
Company counts here are *planning targets* to be replaced by measured float-adjusted market capitalisation from a
licensed provider; they are not a company list. No company is listed from memory.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, stats

# iso3: (name, region, currency, accounting standard, OECD CLI available, planning target companies)
ECONOMIES = {
    "USA": ("United States", "Americas", "USD", "US GAAP", True, 300),
    "CAN": ("Canada", "Americas", "CAD", "IFRS (some US GAAP filers)", True, 40),
    "MEX": ("Mexico", "Americas", "MXN", "IFRS", True, 15),
    "BRA": ("Brazil", "Americas", "BRL", "IFRS (CPC)", True, 20),
    "CHL": ("Chile", "Americas", "CLP", "IFRS", True, 8),
    "GBR": ("United Kingdom", "Europe", "GBP", "UK-adopted IFRS", True, 45),
    "DEU": ("Germany", "Europe", "EUR", "EU IFRS", True, 35),
    "FRA": ("France", "Europe", "EUR", "EU IFRS", True, 35),
    "ITA": ("Italy", "Europe", "EUR", "EU IFRS", True, 20),
    "ESP": ("Spain", "Europe", "EUR", "EU IFRS", True, 20),
    "NLD": ("Netherlands", "Europe", "EUR", "EU IFRS", True, 25),
    "BEL": ("Belgium", "Europe", "EUR", "EU IFRS", True, 8),
    "CHE": ("Switzerland", "Europe", "CHF", "IFRS / US GAAP / Swiss GAAP FER", True, 30),
    "SWE": ("Sweden", "Europe", "SEK", "EU IFRS", True, 20),
    "DNK": ("Denmark", "Europe", "DKK", "EU IFRS", True, 12),
    "NOR": ("Norway", "Europe", "NOK", "IFRS", True, 10),
    "POL": ("Poland", "Europe", "PLN", "EU IFRS", True, 10),
    "TUR": ("Turkey", "Europe", "TRY", "TFRS (IFRS-based; IAS 29 hyperinflation)", True, 10),
    "ISR": ("Israel", "Middle East & Africa", "ILS", "IFRS", True, 10),
    "SAU": ("Saudi Arabia", "Middle East & Africa", "SAR", "IFRS as endorsed by SOCPA", False, 18),
    "ZAF": ("South Africa", "Middle East & Africa", "ZAR", "IFRS", True, 12),
    "JPN": ("Japan", "Asia-Pacific", "JPY", "J-GAAP / IFRS / US GAAP", True, 70),
    "CHN": ("China", "Asia-Pacific", "CNY", "CAS (IFRS-converged); HK listings IFRS/HKFRS", True, 60),
    "IND": ("India", "Asia-Pacific", "INR", "Ind AS (IFRS-converged)", True, 45),
    "KOR": ("South Korea", "Asia-Pacific", "KRW", "K-IFRS", True, 30),
    "TWN": ("Taiwan", "Asia-Pacific", "TWD", "Taiwan-IFRS", False, 30),
    "AUS": ("Australia", "Asia-Pacific", "AUD", "AASB (IFRS-equivalent)", True, 30),
    "IDN": ("Indonesia", "Asia-Pacific", "IDR", "PSAK (IFRS-converged)", True, 12),
    "SGP": ("Singapore", "Asia-Pacific", "SGD", "SFRS(I) (IFRS-identical)", False, 12),
    "THA": ("Thailand", "Asia-Pacific", "THB", "TFRS (IFRS-converged)", False, 8),
}
TARGET_TOTAL = 1000
MIN_PER_ECONOMY = 6


def allocation(float_caps: dict[str, float] | None = None, total: int = TARGET_TOTAL, floor: int = MIN_PER_ECONOMY) -> dict:
    """Company count per economy. With measured float caps (USD) the split is cap-proportional with a floor and largest-
    remainder rounding; without them the planning targets are returned and labelled as such."""
    if not float_caps:
        return {"basis": "planning targets (replace with measured float-adjusted market cap)",
                "counts": {k: v[5] for k, v in ECONOMIES.items()}}
    caps = {k: float_caps[k] for k in ECONOMIES if float_caps.get(k)}
    missing = sorted(set(ECONOMIES) - set(caps))
    spare = total - floor * len(caps)
    tot = sum(caps.values())
    raw = {k: floor + spare * c / tot for k, c in caps.items()}
    cnt = {k: int(math.floor(v)) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - cnt[k], reverse=True)[:total - sum(cnt.values())]:
        cnt[k] += 1
    return {"basis": "float-adjusted market cap", "counts": cnt, "missing_caps": missing}


SELECTION_RULE = ("On each rebalance date, per economy: primary listings (ADRs collapse to their issuer) of common equity, "
                  "ranked by float-adjusted market cap as known on that date, with a 20-day median traded value >= USD 5m; "
                  "take the economy's count. Membership is recorded in the security master with start/end dates, so the "
                  "historical universe includes companies that later delisted.")

# ------------------------------------------------------------------ accounting & currency normalisation
GAAP_IFRS = [
    {"item": "Leases", "difference": "IFRS 16 capitalises nearly all leases (depreciation + interest); US GAAP operating-lease cost sits in operating expense.",
     "treatment": "EBITDA and net debt compared ex-lease: subtract IFRS lease depreciation/interest from EBITDA and lease liabilities from net debt when reported; otherwise flag 'lease basis differs'."},
    {"item": "Interest and dividends in cash flow", "difference": "IFRS allows interest paid in operating or financing; US GAAP requires operating.",
     "treatment": "Operating cash flow normalised to 'after interest paid' (subtract interest paid when classified as financing)."},
    {"item": "Development costs", "difference": "IAS 38 capitalises qualifying development; US GAAP expenses most R&D.",
     "treatment": "R&D intensity uses expensed + capitalised development where disclosed; FCF uses capex including capitalised development."},
    {"item": "Inventory", "difference": "LIFO allowed under US GAAP, prohibited under IFRS.", "treatment": "Add back LIFO reserve where disclosed before inventory-days comparisons."},
    {"item": "Impairment reversals", "difference": "IFRS permits reversals (except goodwill); US GAAP does not.", "treatment": "Reversals excluded from normalised operating income."},
    {"item": "Hyperinflation", "difference": "IAS 29 restatement (e.g. Turkey since 2022, Argentina).", "treatment": "Flag; growth and margin trends are not compared across the restatement."},
    {"item": "Reporting frequency", "difference": "Semi-annual reporting in UK/EU/Australia vs quarterly in US/Japan.",
     "treatment": "TTM built from the latest two halves; staleness shown; publication lag set per economy."},
]


def normalise_ifrs(flow: dict, inst: dict, standard: str) -> tuple[dict, dict, list[str]]:
    """Apply the GAAP/IFRS adjustments that the reported fields allow; return adjusted copies and a log.
    Missing inputs leave the item unadjusted and flagged — never assumed to be zero."""
    f, i, log = dict(flow), dict(inst), []
    if "IFRS" not in standard and "AASB" not in standard and "Ind AS" not in standard and "CAS" not in standard:
        return f, i, log
    if f.get("ebitda") is not None:
        if f.get("lease_depreciation") is not None and f.get("lease_interest") is not None:
            f["ebitda"] = f["ebitda"] - f["lease_depreciation"] - f["lease_interest"]
            log.append("EBITDA shown ex-IFRS 16 lease cost")
        else:
            log.append("EBITDA on IFRS 16 basis (lease cost not disclosed): not comparable with US GAAP EBITDA")
    if f.get("interest_paid_in_financing") and f.get("ocf") is not None:
        if f.get("interest_paid") is not None:
            f["ocf"] = f["ocf"] - f["interest_paid"]
            log.append("OCF restated after interest paid (IFRS classification: financing)")
        else:
            log.append("interest paid classified in financing but amount missing: OCF overstated vs US GAAP")
    if i.get("lease_liabilities") is not None and i.get("debt") is not None:
        i["debt_ex_leases"] = i["debt"] - i["lease_liabilities"]
        log.append("debt ex-lease liabilities available for comparison")
    return f, i, log


def fx_rate(fx: pd.Series, d, kind: str = "spot", start=None) -> float | None:
    """USD per unit of currency, point in time: spot = last observation on or before d (balance sheets, prices);
    average = mean over (start, d] (income/cash-flow items). Missing data -> None, never a later rate."""
    s = fx.dropna()
    if kind == "spot":
        s = s.loc[:pd.Timestamp(d)]
        return float(s.iloc[-1]) if len(s) else None
    w = s.loc[pd.Timestamp(start) + pd.Timedelta(days=1):pd.Timestamp(d)]
    return float(w.mean()) if len(w) >= 3 else None


def to_usd(value, ccy: str, fx: dict[str, pd.Series], d, kind: str = "spot", start=None) -> float | None:
    if value is None:
        return None
    if ccy == "USD":
        return float(value)
    if ccy not in fx:
        return None
    r = fx_rate(fx[ccy], d, kind, start)
    return None if r is None else float(value) * r


# ------------------------------------------------------------------ macro catalogue (30 economies)
DIMENSIONS = {
    "growth": ["OECD Composite Leading Indicator (amplitude adjusted)", "real GDP growth (quarterly, y/y)", "industrial production (y/y)"],
    "inflation": ["headline CPI (y/y)", "core CPI (y/y)", "distance from inflation target"],
    "labour": ["unemployment rate (change over 12m)"],
    "monetary": ["policy rate (BIS)", "6-month change in policy rate", "real policy rate (policy - core CPI)"],
    "financial": ["10y government yield", "2s10s curve", "credit-to-GDP gap (BIS)", "equity drawdown of the country ETF/index"],
    "external": ["current account (% GDP, IMF WEO)", "trade-weighted currency (12m change)"],
}
SOURCES = {
    "OECD": {"url": "https://sdmx.oecd.org/public/rest/", "licence": "OECD terms: free reuse with attribution", "vintages": "MEI original-release / revisions database for selected series"},
    "IMF": {"url": "https://www.imf.org/external/datamapper/api/v1/", "licence": "IMF copyright; free reuse with attribution", "vintages": "WEO edition archive (Apr/Oct)"},
    "BIS": {"url": "https://stats.bis.org/api/v1/", "licence": "BIS terms: free reuse with attribution", "vintages": "none published; archive forward"},
    "FRED/ALFRED": {"url": "https://api.stlouisfed.org/fred/", "licence": "free with key (FRED_API_KEY); third-party series carry owners' terms", "vintages": "ALFRED full vintages (US)"},
    "DBnomics": {"url": "https://api.db.nomics.eu/v22/", "licence": "mirrors source licences", "vintages": "none"},
    "National statistics offices / central banks": {"url": "per economy", "licence": "per source", "vintages": "rarely"},
}
PUB_LAG_DAYS = {"CLI": 40, "CPI": 20, "GDP": 60, "unemployment": 35, "policy": 1, "yields": 1, "credit_gap": 120, "current_account": 100}


def catalogue() -> list[dict]:
    """Per economy: which dimension inputs are obtainable from free sources and which are not."""
    out = []
    for iso, (name, region, ccy, acct, cli, _) in ECONOMIES.items():
        rows = {"growth": ("OECD CLI" if cli else "no OECD CLI: GDP / industrial production only (lower frequency)"),
                "inflation": "OECD / IMF CPI" if iso != "TWN" else "DGBAS CPI (Taiwan not in IMF/OECD CPI datasets)",
                "labour": "OECD / national LFS",
                "monetary": "BIS central bank policy rates" if iso not in ("SGP",) else "MAS uses an exchange-rate band, not a policy rate: monetary layer from SGD NEER slope (not available free)",
                "financial": "OECD long-term rates + BIS credit gap" if iso not in ("TWN", "SAU") else "BIS credit gap only; 10y yield from national source",
                "external": "IMF WEO"}
        prod = iso in {c[0] for c in config.COUNTRIES}
        out.append({"iso3": iso, "name": name, "region": region, "currency": ccy, "accounting": acct, "production": prod,
                    "inputs": rows, "vintage_history": "ALFRED (full)" if iso == "USA" else "archive forward from first collection; OECD revisions DB where available"})
    return out


# ------------------------------------------------------------------ point-in-time inputs and vintages
def known_value(s: pd.Series | None, asof, lag_days: int) -> tuple[float, str] | None:
    """Last observation whose period end + publication lag is on or before `asof` (no look-ahead)."""
    if s is None or not len(s):
        return None
    idx = s.dropna()
    if isinstance(idx.index, pd.PeriodIndex):
        ends = idx.index.to_timestamp(how="end")
    else:
        ends = pd.DatetimeIndex(idx.index)
    ok = (ends + pd.Timedelta(days=lag_days)) <= pd.Timestamp(asof)
    if not ok.any():
        return None
    j = np.where(ok)[0][-1]
    return float(idx.iloc[j]), str(ends[j].date())


class VintageStore:
    """Append-only archive of series as retrieved. A vintage, once written, is never overwritten; a later retrieval of the
    same day is rejected unless identical. `as_of(series, date)` returns what was known on that date."""

    def __init__(self, root: Path):
        self.root = Path(root)

    def _p(self, sid: str) -> Path:
        return self.root / (sid.replace("/", "_") + ".json")

    def save(self, sid: str, retrieved: str, s: pd.Series) -> bool:
        p = self._p(sid)
        doc = json.loads(p.read_text()) if p.exists() else {"series": sid, "vintages": {}}
        payload = {str(k): (None if pd.isna(v) else float(v)) for k, v in s.items()}
        if retrieved in doc["vintages"]:
            if doc["vintages"][retrieved] != payload:
                raise ValueError(f"vintage {sid}@{retrieved} already archived with different values; archives are append-only")
            return False
        doc["vintages"][retrieved] = payload
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, sort_keys=True))
        tmp.replace(p)
        return True

    def as_of(self, sid: str, d: str) -> pd.Series | None:
        p = self._p(sid)
        if not p.exists():
            return None
        v = json.loads(p.read_text())["vintages"]
        keys = sorted(k for k in v if k <= d)
        if not keys:
            return None
        return pd.Series({k: x for k, x in v[keys[-1]].items() if x is not None}, dtype=float).sort_index()

    def first_vintage(self, sid: str) -> str | None:
        p = self._p(sid)
        return min(json.loads(p.read_text())["vintages"]) if p.exists() else None


# ------------------------------------------------------------------ layered regimes
@dataclass
class RegimeInputs:
    cli_level: float | None = None        # OECD CLI, 100 = trend
    cli_change_3m: float | None = None
    cpi_yoy: float | None = None
    cpi_ref: float | None = None          # inflation target, or trailing 5y median when no target
    policy_change_6m: float | None = None  # percentage points
    real_policy_rate: float | None = None
    curve_2s10s: float | None = None
    credit_gap: float | None = None
    drawdown: float | None = None         # equity market drawdown (<= 0)


def regime(x: RegimeInputs) -> dict:
    """Growth x inflation core quadrant plus monetary and financial layers. Each layer is None (not 'neutral') when its
    inputs are missing, and the layers used are listed."""
    core = None
    if x.cli_change_3m is not None and x.cpi_yoy is not None and x.cpi_ref is not None:
        up = x.cli_change_3m > 0
        hot = x.cpi_yoy > x.cpi_ref
        core = {(True, False): "goldilocks (growth up, inflation below reference)", (True, True): "reflation (growth up, inflation above)",
                (False, True): "stagflation risk (growth down, inflation above)", (False, False): "disinflationary slowdown"}[(up, hot)]
    phase = None
    if x.cli_level is not None and x.cli_change_3m is not None:
        phase = ("expansion" if x.cli_change_3m > 0 else "downturn") if x.cli_level >= 100 else ("recovery" if x.cli_change_3m > 0 else "contraction")
    mon = None
    if x.policy_change_6m is not None:
        mon = "tightening" if x.policy_change_6m >= 0.25 else "easing" if x.policy_change_6m <= -0.25 else "on hold"
        if x.real_policy_rate is not None:
            mon += " (restrictive)" if x.real_policy_rate > 1.0 else " (accommodative)" if x.real_policy_rate < -0.5 else " (neutral-ish)"
    stress = [v for v in ((x.curve_2s10s is not None and x.curve_2s10s < 0), (x.credit_gap is not None and x.credit_gap > 10),
                          (x.drawdown is not None and x.drawdown < -0.20)) if v is not None]
    fin = None
    have = sum(v is not None for v in (x.curve_2s10s, x.credit_gap, x.drawdown))
    if have:
        n = sum(bool(v) for v in stress)
        fin = "stressed" if n >= 2 else "watch" if n == 1 else "calm"
    used = [k for k, v in vars(x).items() if v is not None]
    return {"core": core, "cycle_phase": phase, "monetary": mon, "financial": fin, "inputs_used": used,
            "confidence": "low" if core is None else "medium" if not (mon and fin) else "high"}


def regime_asof(series: dict[str, pd.Series], asof, cpi_ref: float | None) -> dict:
    """Regime from raw series using only what was published by `asof` (lags from PUB_LAG_DAYS)."""
    def kv(k, lag):
        r = known_value(series.get(k), asof, lag)
        return r[0] if r else None

    cli = series.get("cli")
    chg = None
    if cli is not None:
        known = cli.dropna()
        ends = known.index.to_timestamp(how="end") if isinstance(known.index, pd.PeriodIndex) else pd.DatetimeIndex(known.index)
        k = known[(ends + pd.Timedelta(days=PUB_LAG_DAYS["CLI"])) <= pd.Timestamp(asof)]
        chg = float(k.iloc[-1] - k.iloc[-4]) if len(k) >= 4 else None
    pol = series.get("policy")
    pchg = None
    if pol is not None:
        p = pol.dropna().loc[:pd.Timestamp(asof)]
        pp = p.loc[:pd.Timestamp(asof) - pd.DateOffset(months=6)]
        pchg = float(p.iloc[-1] - pp.iloc[-1]) if len(p) and len(pp) else None
    cpi = kv("cpi_yoy", PUB_LAG_DAYS["CPI"])
    core_cpi = kv("core_cpi_yoy", PUB_LAG_DAYS["CPI"])
    pr = kv("policy", PUB_LAG_DAYS["policy"])
    return regime(RegimeInputs(cli_level=kv("cli", PUB_LAG_DAYS["CLI"]), cli_change_3m=chg, cpi_yoy=cpi, cpi_ref=cpi_ref,
                               policy_change_6m=pchg, real_policy_rate=(pr - core_cpi) if pr is not None and core_cpi is not None else None,
                               curve_2s10s=kv("curve", 1), credit_gap=kv("credit_gap", PUB_LAG_DAYS["credit_gap"]), drawdown=kv("drawdown", 1)))


# ------------------------------------------------------------------ out-of-sample leading-indicator test
def oos_lead_test(x: pd.Series, y: pd.Series, horizon: int, first_oos: str, min_train: int = 36) -> dict:
    """Does x_t forecast y_{t+h} out of sample? Expanding-window OLS forecasts vs the expanding historical mean.
    Reports OOS R^2 (Campbell-Thompson) and a Diebold-Mariano HAC t on the squared-error differential. The model at
    each forecast date is fitted only on pairs whose target was already observed (t+h <= forecast date)."""
    df = pd.concat({"x": x, "y": y}, axis=1).dropna()
    df["y_fwd"] = df["y"].shift(-horizon)
    rows = []
    for i, d in enumerate(df.index):
        if str(d.date() if hasattr(d, "date") else d) < first_oos or pd.isna(df["y_fwd"].iloc[i]):
            continue
        train = df.iloc[: max(0, i - horizon + 1)].dropna(subset=["y_fwd"])
        if len(train) < min_train:
            continue
        b = np.polyfit(train["x"], train["y_fwd"], 1)
        f_model = b[0] * df["x"].iloc[i] + b[1]
        f_mean = train["y_fwd"].mean()
        a = df["y_fwd"].iloc[i]
        rows.append((d, (a - f_model) ** 2, (a - f_mean) ** 2))
    if len(rows) < 12:
        return {"status": "insufficient", "n_oos": len(rows)}
    e_m, e_b = np.array([r[1] for r in rows]), np.array([r[2] for r in rows])
    dm = stats.newey_west_t(e_b - e_m, lags=max(horizon - 1, 1))
    return {"status": "ok", "n_oos": len(rows), "first": str(rows[0][0]), "last": str(rows[-1][0]),
            "oos_r2": float(1 - e_m.sum() / e_b.sum()), "dm_t": dm["t"], "dm_p": dm.get("p_two_sided"),
            "verdict": "adds out-of-sample information" if (dm["t"] or 0) > 1.65 and e_m.sum() < e_b.sum() else "no reliable out-of-sample gain"}


# ------------------------------------------------------------------ coverage report
def coverage(master, stocks: list[dict], companies: dict, provider_status: dict, asof: str) -> dict:
    """Per economy: planning target vs what the build actually holds (members, fundamentals, prices, valuation)."""
    alloc = allocation()["counts"]
    mem = master.members(asof) if master else []
    by = {}
    for x in mem:
        c = master.issuers[x.issuer_id].country or "UNK"
        by.setdefault(c, []).append(x.ticker)
    rows = []
    for iso, (name, region, ccy, acct, cli, _) in ECONOMIES.items():
        t = by.get(iso, [])
        fund = sum(1 for k in t if (companies.get(k) or {}).get("fundamentals"))
        val = sum(1 for k in t if ((companies.get(k) or {}).get("valuation") or {}).get("status") == "valued")
        px = sum(1 for s in stocks if s["ticker"] in t and s.get("price") is not None)
        rows.append({"iso3": iso, "name": name, "region": region, "target": alloc[iso], "members": len(t), "fundamentals": fund,
                     "prices": px, "valued": val, "coverage_pct": round(100 * len(t) / alloc[iso], 1),
                     "blocker": None if t else ("no licensed non-US listings/fundamentals provider configured (EODHD_API_KEY or FMP_API_KEY)" if iso != "USA" else "universe not built")})
    tot = {k: sum(r[k] for r in rows) for k in ("target", "members", "fundamentals", "prices", "valued")}
    return {"asof": asof, "economies": rows, "totals": tot, "providers": provider_status, "selection_rule": SELECTION_RULE,
            "gaap_ifrs": GAAP_IFRS}
