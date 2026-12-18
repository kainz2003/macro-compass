"""Research-only EDGAR downloads for the post-v4 programme (separate caches; existing `sec/` cache untouched).

sec_sub/{cik}.json.gz   filing history from data.sec.gov/submissions (all pages): SEC comment letters (UPLOAD),
                        company responses (CORRESP), 8-K items (e.g. 4.02 non-reliance, 2.02 results), 10-K/10-Q dates.
sec_extra/{cik}.json.gz extra XBRL company-facts tags (pension, tax, deferred revenue, bank, insurer, impairment),
                        every unit kept, rows = [start, end, value, filed, form]; values usable the day after `filed`.
"""
from __future__ import annotations

import logging
import time

from . import store
from .ciks import sec_headers

log = logging.getLogger("compass")
SUB_URL = "https://data.sec.gov/submissions/{name}"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
KEEP_FORMS = {"UPLOAD", "CORRESP", "8-K", "8-K/A", "10-K", "10-K/A", "10-K405", "10-Q", "10-Q/A", "NT 10-K", "NT 10-Q",
              "10-KT", "20-F", "40-F", "6-K"}
EXTRA_TAGS = [
    # pension
    "DefinedBenefitPlanAssumptionsUsedCalculatingBenefitObligationDiscountRate", "DefinedBenefitPlanBenefitObligation",
    "DefinedBenefitPlanFairValueOfPlanAssets", "DefinedBenefitPlanFundedStatusOfPlan",
    # tax
    "UnrecognizedTaxBenefits", "DeferredTaxAssetsValuationAllowance", "DeferredTaxAssetsGross", "DeferredTaxAssetsNet",
    "DeferredIncomeTaxAssetsNet", "EffectiveIncomeTaxRateContinuingOperations", "IncomeTaxesPaidNet", "IncomeTaxExpenseBenefit",
    # revenue quality / software
    "ContractWithCustomerLiabilityCurrent", "ContractWithCustomerLiability", "DeferredRevenueCurrent", "DeferredRevenue",
    "AllowanceForDoubtfulAccountsReceivableCurrent",
    # banks
    "FinancingReceivableAllowanceForCreditLosses", "AllowanceForLoanAndLeaseLosses", "FinancingReceivableAllowanceForCreditLossExcludingAccruedInterest",
    "NoninterestBearingDepositLiabilities", "InterestBearingDepositLiabilities", "TimeDeposits",
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax", "HeldToMaturitySecurities", "TierOneLeverageCapitalToAverageAssets",
    # insurers
    "LiabilityForUnpaidClaimsAndClaimsAdjustmentExpenseIncurredClaimsPriorYears",
    "LiabilityForUnpaidClaimsAndClaimsAdjustmentExpenseIncurredClaimsCurrentYear",
    "LiabilityForClaimsAndClaimsAdjustmentExpense", "LiabilityForUnpaidClaimsAndClaimsAdjustmentExpenseNet",
    # write-downs (outcomes and warnings)
    "GoodwillImpairmentLoss", "AssetImpairmentCharges", "InventoryWriteDown", "RestructuringCharges",
    # REITs / energy (coverage check only)
    "RealEstateInvestmentPropertyNet", "OperatingLeasesIncomeStatementLeaseRevenue", "ProvedDevelopedAndUndevelopedReservesNet",
]


def _get(url: str, session, tries: int = 3):
    import requests
    for i in range(tries):
        try:
            r = (session or requests).get(url, headers=sec_headers(), timeout=60)
            time.sleep(0.12)
            if r.status_code in (200, 404):
                return r
        except requests.RequestException as e:
            log.warning("%s attempt %s: %s", url, i + 1, e)
        time.sleep(2 * (i + 1))
    return None


def _rows(block: dict) -> dict:
    f = block.get("filings", block)
    cols = ["form", "filingDate", "acceptanceDateTime", "accessionNumber", "items", "reportDate", "primaryDocument"]
    n = len(f.get("form", []))
    return [{c: (f.get(c) or [None] * n)[i] for c in cols} for i in range(n) if f["form"][i] in KEEP_FORMS]


def submissions(cik: int, session=None) -> dict:
    p = store.path("sec_sub", f"{int(cik):010d}.json.gz")
    if p.exists():
        return store.read(p)
    r = _get(SUB_URL.format(name=f"CIK{int(cik):010d}.json"), session)
    if r is None:
        return {"status": "error"}
    if r.status_code == 404:
        out = {"status": "not_found"}
    else:
        j = r.json()
        rows = _rows(j["filings"]["recent"])
        for extra in j["filings"].get("files", []):
            r2 = _get(SUB_URL.format(name=extra["name"]), session)
            if r2 is None or r2.status_code != 200:
                return {"status": "error"}              # incomplete history is not cached
            rows += _rows(r2.json())
        out = {"status": "ok", "cik": int(cik), "name": j.get("name"), "sic": j.get("sic"), "rows": rows}
    store.write(p, out)
    return out


def facts_extra(cik: int, session=None) -> dict:
    p = store.path("sec_extra", f"{int(cik):010d}.json.gz")
    if p.exists():
        return store.read(p)
    r = _get(FACTS_URL.format(cik=int(cik)), session)
    if r is None:
        return {"status": "error"}
    if r.status_code == 404:
        out = {"status": "not_found"}
    else:
        gaap = (r.json().get("facts") or {}).get("us-gaap") or {}
        items = {}
        for tag in EXTRA_TAGS:
            for unit, rows in (gaap.get(tag, {}).get("units") or {}).items():
                keep = [[x.get("start"), x["end"], float(x["val"]), x["filed"], x.get("form")]
                        for x in rows if x.get("end") and x.get("filed") and isinstance(x.get("val"), (int, float))]
                if keep:
                    items.setdefault(tag, {})[unit] = keep
        out = {"status": "ok", "cik": int(cik), "items": items}
    store.write(p, out)
    return out


def download_all(ciks: list[int]) -> dict:
    import requests
    s = requests.Session()
    st = {"sub": {}, "facts": {}}
    for i, c in enumerate(sorted(set(int(x) for x in ciks))):
        st["sub"][c] = submissions(c, s).get("status")
        st["facts"][c] = facts_extra(c, s).get("status")
        if i % 50 == 0:
            log.warning("filings %s/%s", i, len(ciks))
    return {k: {s_: sum(1 for v in d.values() if v == s_) for s_ in set(d.values())} for k, d in st.items()}


def chain_ciks(cmap: dict) -> list[int]:
    out = []
    for v in cmap.values():
        out += [x["cik"] for x in v.get("predecessors", [])] + ([v["cik"]] if v.get("cik") else [])
    return sorted({int(c) for c in out})
