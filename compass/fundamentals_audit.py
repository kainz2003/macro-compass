"""Fail-closed audit of historical SEC financial statements."""
from __future__ import annotations

from datetime import date

US_MICS = {"XNYS", "XNAS", "XASE", "ARCX", "BATS", "IEXG"}

# Annual SEC filings can be almost a year old at the end of a reporting cycle.
MAX_FILING_AGE_DAYS = 400
MIN_ANNUAL_PERIODS = 3
BALANCE_TOLERANCE = 0.01


def _versions(history: dict, item: str, period: str, today: date):
    """Return the latest version of an observation filed on or before today."""
    obs = ((history.get(item) or {}).get("obs") or {}).get(period) or []
    valid = [
        row for row in obs
        if isinstance(row, (list, tuple))
        and len(row) >= 3
        and row[0]
        and row[0] <= today.isoformat()
    ]
    if not valid:
        return None
    # Lower tag priority number wins when filing dates are identical.
    return max(valid, key=lambda row: (row[0], -(row[4] if len(row) > 4 else 0)))


def _annual_periods(history: dict, item: str, today: date) -> set[str]:
    """Annual flow observations are already duration-filtered by financials.extract."""
    section = history.get(item) or {}
    if section.get("kind") != "flow":
        return set()
    return {
        period for period in (section.get("obs") or {})
        if _versions(history, item, period, today) is not None
    }


def _latest_instant(history: dict, item: str, today: date):
    section = history.get(item) or {}
    if section.get("kind") != "instant":
        return None
    candidates = []
    for period in section.get("obs") or {}:
        row = _versions(history, item, period, today)
        if row is not None:
            candidates.append((period, row))
    return max(candidates, key=lambda x: x[0]) if candidates else None


def classify(company: dict, provider_fundamentals: dict | None,
             sec_metrics=None, cfg=None, today: date | None = None) -> dict:
    """Classify statement history as verified only when all audit gates pass."""
    today = today or date.today()
    reasons = []
    latest_filing = None

    def result(status):
        return {
            "fundamentals_status": status,
            "partial_reasons": reasons,
            "latest_filing_date": latest_filing,
        }

    if (company or {}).get("mic") not in US_MICS:
        reasons.append("not a supported US SEC filer")
        return result("not_applicable")

    if not isinstance(provider_fundamentals, dict):
        reasons.append("no archived SEC fundamentals")
        return result("partial")

    history = provider_fundamentals.get("history") or {}
    if not isinstance(history, dict) or not history:
        reasons.append("no SEC statement history")
        return result("partial")

    # Income statement and cash-flow statement: require three common annual periods.
    required_flows = ("revenue", "net_income", "ocf")
    period_sets = {item: _annual_periods(history, item, today) for item in required_flows}

    for item, periods in period_sets.items():
        if len(periods) < MIN_ANNUAL_PERIODS:
            reasons.append(f"{item}: fewer than {MIN_ANNUAL_PERIODS} annual periods")

    common_periods = set.intersection(*period_sets.values()) if period_sets else set()
    if len(common_periods) < MIN_ANNUAL_PERIODS:
        reasons.append("income and cash-flow statements lack three common annual periods")

    # Balance sheet: all three components must exist for the same latest period.
    balance_items = ("assets", "liabilities", "equity")
    balance_rows = {item: _latest_instant(history, item, today) for item in balance_items}
    if any(row is None for row in balance_rows.values()):
        reasons.append("balance sheet missing assets, liabilities, or equity")
    else:
        common_balance_periods = set.intersection(*[
            set((history.get(item) or {}).get("obs") or {})
            for item in balance_items
        ])
        common_balance_periods = {
            p for p in common_balance_periods
            if all(_versions(history, item, p, today) is not None for item in balance_items)
        }

        if not common_balance_periods:
            reasons.append("balance-sheet items have no common reporting period")
        else:
            period = max(common_balance_periods)
            rows = {item: _versions(history, item, period, today) for item in balance_items}
            assets, liabilities, equity = (float(rows[k][1]) for k in balance_items)
            tolerance = max(1.0, abs(assets) * BALANCE_TOLERANCE)
            if abs(assets - liabilities - equity) > tolerance:
                reasons.append("balance sheet does not balance within 1% of assets")

    # Determine the latest filing date across the audited observations.
    filing_dates = []
    for item_data in history.values():
        for versions in (item_data.get("obs") or {}).values():
            for row in versions:
                if (isinstance(row, (list, tuple)) and len(row) >= 1
                        and row[0] and row[0] <= today.isoformat()):
                    filing_dates.append(row[0])

    if filing_dates:
        latest_filing = max(filing_dates)
        age = (today - date.fromisoformat(latest_filing)).days
        if age < 0 or age > MAX_FILING_AGE_DAYS:
            reasons.append(f"latest SEC filing is stale ({age} days)")
    else:
        reasons.append("no dated SEC filings in statement history")

    return result("verified" if not reasons else "partial")