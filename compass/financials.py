"""Reported financials from SEC Company Facts, kept with their filing dates (Phase 6A).

The Company Facts document is already downloaded for every stock by fetchers.fetch_sec (for Phase 2
verification). This module reduces the same document, with no extra request, to:
  ttm       trailing-twelve-month flows (income and cash-flow lines), same method as verify.ttm_flow
  instant   latest balance-sheet values (and ratios such as regulatory capital, where tagged)
  history   annual flows and period-end instants, EVERY version with its filing date and form, so a value can be
            reconstructed as it was known on any past date (point in time) and revisions are visible
Nothing is estimated here. Items a company does not tag are simply absent; metrics.py decides what that means.
Tag lists follow the us-gaap taxonomy; where several tags express the same item they are tried in order and the
tag actually used is recorded. IFRS filers (20-F/40-F with ifrs-full facts) are not covered.
"""
from __future__ import annotations

from datetime import date

from .verify import FORMS, TAGS, TOL_DAYS, _d, _dedupe, _num, ttm_flow

MONEY, SHARES, PURE, PER_SHARE = "money", "shares", "pure", "per_share"

# item -> (kind, unit class, candidate tags in priority order)
ITEMS = {
    # income statement / cash flow (durations)
    "revenue": ("flow", MONEY, TAGS["revenue"]),
    "gross_profit": ("flow", MONEY, ["GrossProfit"]),
    "operating_income": ("flow", MONEY, TAGS["operating_income"]),
    "net_income": ("flow", MONEY, TAGS["net_income"]),
    "ocf": ("flow", MONEY, ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"]),
    "capex": ("flow", MONEY, ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets", "PaymentsForCapitalImprovements"]),
    "rnd": ("flow", MONEY, ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"]),
    "da": ("flow", MONEY, ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortization", "Depreciation"]),
    "interest_expense": ("flow", MONEY, ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"]),
    "sbc": ("flow", MONEY, ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"]),
    "dividends": ("flow", MONEY, ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"]),
    "buybacks": ("flow", MONEY, ["PaymentsForRepurchaseOfCommonStock"]),
    "cost_of_revenue": ("flow", MONEY, ["CostOfRevenue", "CostOfGoodsAndServicesSold"]),
    # banks
    "nii": ("flow", MONEY, ["InterestIncomeExpenseNet"]),
    "net_charge_offs": ("flow", MONEY, ["FinancingReceivableAllowanceForCreditLossWriteoffAfterRecovery", "AllowanceForLoanAndLeaseLossesWriteOffsNet"]),
    "provision": ("flow", MONEY, ["ProvisionForLoanLeaseAndOtherLosses", "ProvisionForLoanAndLeaseLosses", "FinancingReceivableCreditLossExpenseReversal"]),
    "noninterest_income": ("flow", MONEY, ["NoninterestIncome"]),
    "noninterest_expense": ("flow", MONEY, ["NoninterestExpense"]),
    # insurers
    "premiums": ("flow", MONEY, ["PremiumsEarnedNet", "PremiumsEarnedNetPropertyAndCasualty"]),
    "claims": ("flow", MONEY, ["PolicyholderBenefitsAndClaimsIncurredNet", "IncurredClaimsPropertyCasualtyAndLiability"]),
    "acquisition_costs": ("flow", MONEY, ["AmortizationOfDeferredPolicyAcquisitionCosts", "DeferredPolicyAcquisitionCostAmortizationExpense"]),
    "other_underwriting_expense": ("flow", MONEY, ["OtherUnderwritingExpense"]),
    "investment_income": ("flow", MONEY, ["NetInvestmentIncome"]),
    # REITs (approximate FFO inputs)
    "gain_on_property_sales": ("flow", MONEY, ["GainsLossesOnSalesOfInvestmentRealEstate", "GainLossOnSaleOfRealEstateInvestmentProperty",
                                               "GainLossOnDispositionOfAssets1", "GainLossOnSaleOfPropertyPlantEquipment"]),
    # per share / share counts
    "eps_diluted": ("flow", PER_SHARE, ["EarningsPerShareDiluted"]),
    "shares_diluted": ("flow", SHARES, ["WeightedAverageNumberOfDilutedSharesOutstanding"]),
    # balance sheet (instants)
    "assets": ("instant", MONEY, ["Assets"]),
    "liabilities": ("instant", MONEY, ["Liabilities"]),
    "equity": ("instant", MONEY, TAGS["equity"]),
    "cash": ("instant", MONEY, ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"]),
    # debt: a genuinely combined total is preferred; LongTermDebt is kept separately because filers differ on whether
    # it includes current maturities (metrics.total_debt never assumes it does)
    "debt_combined": ("instant", MONEY, ["DebtLongtermAndShorttermCombinedAmount"]),
    "debt_long_term": ("instant", MONEY, ["LongTermDebt"]),
    "debt_noncurrent": ("instant", MONEY, ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"]),
    "debt_current": ("instant", MONEY, ["LongTermDebtCurrent", "DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"]),
    "short_borrowings": ("instant", MONEY, ["ShortTermBorrowings", "CommercialPaper"]),
    "goodwill": ("instant", MONEY, ["Goodwill"]),
    "intangibles": ("instant", MONEY, ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"]),
    "inventory": ("instant", MONEY, ["InventoryNet"]),
    "loans": ("instant", MONEY, ["LoansAndLeasesReceivableNetReportedAmount", "FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss",
                                 "LoansAndLeasesReceivableNetOfDeferredIncome"]),
    "deposits": ("instant", MONEY, ["Deposits"]),
    "nonaccrual_loans": ("instant", MONEY, ["FinancingReceivableExcludingAccruedInterestNonaccrual", "FinancingReceivableRecordedInvestmentNonaccrualStatus"]),
    "receivables": ("instant", MONEY, ["AccountsReceivableNetCurrent"]),
    "payables": ("instant", MONEY, ["AccountsPayableCurrent"]),
    "minority_interest": ("instant", MONEY, ["MinorityInterest"]),
    "operating_lease_liability": ("instant", MONEY, ["OperatingLeaseLiability"]),
    "rpo": ("instant", MONEY, ["RevenueRemainingPerformanceObligation"]),
    # point-in-time shares outstanding: cover-page count (as of a date shortly before filing), then balance-sheet count
    "shares_outstanding": ("instant", SHARES, ["dei:EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"]),
    "investments": ("instant", MONEY, ["Investments", "MarketableSecurities"]),
    "debt_due_1y": ("instant", MONEY, ["LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"]),
    "debt_due_2y": ("instant", MONEY, ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo"]),
    "debt_due_3y": ("instant", MONEY, ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree"]),
    "debt_due_4y": ("instant", MONEY, ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour"]),
    "debt_due_5y": ("instant", MONEY, ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive"]),
    "debt_due_after_5y": ("instant", MONEY, ["LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"]),
    "cet1_ratio": ("instant", PURE, ["CommonEquityTierOneCapitalRatio", "CommonEquityTierOneCapitalToRiskWeightedAssets"]),
    "tier1_ratio": ("instant", PURE, ["TierOneRiskBasedCapitalToRiskWeightedAssets"]),
}
HISTORY_YEARS = 20                # whole XBRL era (2009+): needed for point-in-time research


def _rows(tag_obj: dict, unit_class: str, currency: str | None) -> tuple[str | None, list]:
    units = tag_obj.get("units", {}) or {}
    if unit_class == MONEY:
        if currency and currency in units:
            return currency, units[currency]
        if "USD" in units:
            return "USD", units["USD"]
        cur = [u for u in units if len(u) == 3 and u.isalpha() and u.isupper()]
        return (cur[0], units[cur[0]]) if len(cur) == 1 else (None, [])
    if unit_class == SHARES:
        return ("shares", units["shares"]) if "shares" in units else (None, [])
    if unit_class == PURE:
        return ("pure", units["pure"]) if "pure" in units else (None, [])
    k = next((u for u in units if u.endswith("/shares")), None)
    return (k, units[k]) if k else (None, [])


def _dur(r) -> int:
    return (_d(r["end"]) - _d(r["start"])).days


def _clean(rows: list, kind: str) -> list:
    out = [r for r in rows if r.get("end") and r.get("form") in FORMS and r.get("filed") and _num(r.get("val")) is not None]
    if kind == "flow":
        out = [r for r in out if r.get("start")]
    else:
        out = [r for r in out if not r.get("start")]
    return out


def _versions(rows: list, kind: str, cutoff: str) -> dict:
    """{period_end: [[filed, value, form, accession], ...]} - annual durations for flows, all period ends for instants;
    every distinct filing date kept (original report first, later restatements after)."""
    out: dict[str, dict] = {}
    for r in rows:
        if r["end"] < cutoff:
            continue
        if kind == "flow" and not (350 <= _dur(r) <= 380):
            continue
        v = out.setdefault(r["end"], {})
        v.setdefault(r["filed"], [r["filed"], float(r["val"]), r.get("form"), r.get("accn")])
    return {e: sorted(v.values()) for e, v in out.items()}


def extract(doc: dict, today: date | None = None) -> dict:
    """Reduce a Company Facts document to TTM flows, latest instants and dated annual history."""
    facts = doc.get("facts", {}) or {}
    gaap = facts.get("us-gaap")
    if not gaap:
        return {"status": "not_available", "reason": "IFRS filer" if "ifrs-full" in facts else "no us-gaap facts"}
    today = today or date.today()
    cutoff = date(today.year - HISTORY_YEARS, 1, 1).isoformat()
    cur = _rows(gaap.get("Revenues") or gaap.get("Assets") or {}, MONEY, None)[0] or "USD"
    ttm, inst, hist, coverage = {}, {}, {}, {}
    for item, (kind, ucls, tags) in ITEMS.items():
        merged: dict[str, list] = {}
        used = []
        best_ttm = None
        latest = None
        dei = facts.get("dei") or {}
        for prio, tag in enumerate(tags):
            src, name = (dei, tag[4:]) if tag.startswith("dei:") else (gaap, tag)
            if name not in src:
                continue
            unit, rows = _rows(src[name], ucls, cur)
            rows = _clean(rows, kind)
            if not rows:
                continue
            used.append(tag)
            for end, vers in _versions(rows, kind, cutoff).items():
                merged.setdefault(end, [v + [prio] for v in vers])          # higher-priority tag wins per period
            if kind == "flow":
                t = ttm_flow(rows)
                if t and (best_ttm is None or t["end"] > best_ttm["end"]):
                    best_ttm = {"value": t["value"], "end": t["end"], "start": t["start"], "filed": t.get("filed"),
                                "method": t["method"], "tag": tag, "unit": unit}
            else:
                r = max(_dedupe(rows, lambda x: x["end"]), key=lambda x: (x["end"], x["filed"]))
                if latest is None or r["end"] > latest["end"]:
                    latest = {"value": float(r["val"]), "end": r["end"], "filed": r["filed"], "form": r.get("form"), "tag": tag, "unit": unit}
        if merged:
            hist[item] = {"kind": kind, "tags": used, "obs": {e: merged[e] for e in sorted(merged)}}
        if best_ttm:
            ttm[item] = best_ttm
        if latest:
            inst[item] = latest
        coverage[item] = bool(merged)
    return {"status": "ok", "currency": cur, "ttm": ttm, "instant": inst, "history": hist, "coverage": coverage}


# ------------------------------------------------------------------ archive and point-in-time view
def merge_history(old: dict | None, new: dict | None) -> dict:
    """Union of dated observations; an observation once archived is never dropped or overwritten, so values as
    originally filed survive even if a later download no longer contains them."""
    out = {k: {"kind": v["kind"], "tags": list(v.get("tags", [])), "obs": {e: [list(x) for x in vs] for e, vs in v["obs"].items()}}
           for k, v in (old or {}).items()}
    for item, v in (new or {}).items():
        o = out.setdefault(item, {"kind": v["kind"], "tags": [], "obs": {}})
        o["tags"] = sorted(set(o["tags"]) | set(v.get("tags", [])))
        for end, vers in v["obs"].items():
            have = {x[0] for x in o["obs"].get(end, [])}
            o["obs"].setdefault(end, []).extend(list(x) for x in vers if x[0] not in have)
            o["obs"][end].sort()
    return out


def known(vers: list, asof: str) -> list | None:
    """The version of a period's value an investor could use on `asof`: the latest filing dated strictly BEFORE that
    day. Company Facts gives the filing date but not the acceptance time, so a filing is treated as usable from the
    next day (an after-hours filing cannot leak into the same day's prices). Later restatements stay invisible until
    they were filed."""
    vs = [v for v in vers if v[0] < asof]
    return max(vs, key=lambda v: v[0]) if vs else None


def as_of(hist: dict, asof: str) -> dict:
    """Point-in-time snapshot: for each item the latest fiscal year (flows) or period end (instants) whose value was
    filed by `asof`, plus the prior fiscal year for growth. Fiscal-year flows, not TTM: quarterly YTD history is not
    archived, so historical metrics are annual and say so."""
    out = {}
    for item, v in (hist or {}).items():
        pts = []
        for end, vers in v["obs"].items():
            k = known(vers, asof)
            if k:
                pts.append((end, k))
        if not pts:
            continue
        pts.sort()
        end, ver = pts[-1]
        filed, val, form = ver[0], ver[1], ver[2]
        accn = ver[3] if len(ver) > 4 else None
        prio = ver[-1] if len(ver) > 3 and isinstance(ver[-1], int) else None
        tags = ITEMS.get(item, (None, None, []))[2]
        rec = {"value": val, "end": end, "filed": filed, "form": form, "accn": accn,
               "tag": tags[prio] if prio is not None and prio < len(tags) else None,
               "basis": "fiscal year" if v["kind"] == "flow" else "period end"}
        if v["kind"] == "flow":
            prev = [p for p in pts if abs((_d(end) - _d(p[0])).days - 365) <= TOL_DAYS + 3]
            if prev:
                rec["prior_value"], rec["prior_end"] = prev[-1][1][1], prev[-1][0]
        out[item] = rec
    return out


def annual_values(hist: dict, item: str, asof: str | None = None) -> list[tuple[str, float]]:
    """[(fiscal year end, value)] known by `asof` (or latest versions), oldest first; used for stability and growth."""
    v = (hist or {}).get(item)
    if not v or v["kind"] != "flow":
        return []
    out = []
    for end, vers in sorted(v["obs"].items()):
        k = known(vers, asof) if asof else max(vers, key=lambda x: x[0])
        if k:
            out.append((end, k[1]))
    return out


# ------------------------------------------------------------------ point-in-time shares and market capitalisation
def split_factor_after(splits: list[tuple[str, float]], d: str) -> float:
    """Product of split ratios with an ex-date after `d` (a 4-for-1 split is 4.0). Multiplying a share count reported
    as of `d` by this factor puts it on today's (split-adjusted) basis, the same basis as split-adjusted prices."""
    f = 1.0
    for ex, ratio in splits or []:
        if ex > d and ratio and ratio > 0:
            f *= ratio
    return f


def shares_as_of(hist: dict, asof: str, splits: list[tuple[str, float]] | None = None) -> dict | None:
    """Latest shares-outstanding count filed before `asof` (cover page or balance sheet, never weighted-average
    diluted shares), split-adjusted to today's basis. Flags a jump that no recorded split explains."""
    v = (hist or {}).get("shares_outstanding")
    if not v:
        return None
    pts = []
    for end, vers in v["obs"].items():
        k = known(vers, asof)
        if k:
            pts.append((end, k))
    if not pts:
        return None
    pts.sort()
    end, ver = pts[-1]
    adj = [(e, k[1] * split_factor_after(splits, e)) for e, k in pts[-3:]]
    flags = []
    for (e0, a0), (e1, a1) in zip(adj, adj[1:]):
        r = a1 / a0 if a0 else None
        if r and (r > 1.8 or r < 0.55):
            flags.append(f"share count changed x{r:.2f} between {e0} and {e1} with no recorded split: check corporate actions")
    tags = ITEMS["shares_outstanding"][2]
    prio = ver[-1] if isinstance(ver[-1], int) else None
    return {"value": ver[1] * split_factor_after(splits, end), "raw": ver[1], "as_of": end, "filed": ver[0],
            "split_factor": split_factor_after(splits, end), "tag": tags[prio] if prio is not None and prio < len(tags) else None,
            "flags": flags}


def market_cap_as_of(close_split_adjusted: float | None, hist: dict, asof: str, splits=None) -> dict | None:
    """Historical market cap = split-adjusted close on the date x split-adjusted shares outstanding known then.
    Missing (None) when either input is unavailable; never estimated from diluted weighted-average shares."""
    sh = shares_as_of(hist, asof, splits)
    if close_split_adjusted is None or not sh or not (close_split_adjusted > 0):
        return None
    return {"value": close_split_adjusted * sh["value"], "shares": sh["value"], "shares_as_of": sh["as_of"], "shares_filed": sh["filed"],
            "flags": sh["flags"], "basis": "split-adjusted close x point-in-time shares outstanding"}


def from_history(hist: dict, asof: str) -> dict:
    """An extract()-shaped record rebuilt from the archive alone (used when today's SEC download failed): fiscal-year
    flows and latest instants known by `asof`, labelled 'archived fiscal year'."""
    snap = as_of(hist, asof)
    ttm = {k: {"value": v["value"], "end": v["end"], "filed": v["filed"], "tag": v.get("tag"), "basis": "archived fiscal year"}
           for k, v in snap.items() if hist[k]["kind"] == "flow"}
    inst = {k: {"value": v["value"], "end": v["end"], "filed": v["filed"], "tag": v.get("tag"), "basis": "archived balance sheet"}
            for k, v in snap.items() if hist[k]["kind"] == "instant"}
    return {"status": "ok", "source": "archive", "ttm": ttm, "instant": inst, "history": hist}
