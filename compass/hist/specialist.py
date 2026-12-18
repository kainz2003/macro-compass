"""Research-only industry specialist signals for insurers, REITs, energy, semiconductors and biopharma (2009+ Johnbrick
panel, SEC XBRL point-in-time values; a value is usable the day after its filing). Every signal carries an a priori sign
(+1: higher is better) fixed before testing; groups and composites are equal-weight means of signed within-industry ranks.
Nothing here feeds production ranking.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import postv4 as PV
from . import store

SIC = {"insurers": (6311, 6321, 6331, 6351, 6361, 6399), "reits": (6798,),
       "energy": (1311, 1381, 1382, 1389, 3533, 2911, 5171, 5172, 4922, 4923, 4610, 4612, 4613),
       "semis": (3674, 3559), "biopharma": (2834, 2835, 2836)}
SUBTYPE = {6311: "life", 6321: "life", 6331: "pc", 6351: "pc", 6361: "pc", 6399: "pc", 1311: "upstream", 1381: "services",
           1382: "services", 1389: "services", 3533: "services", 2911: "refining_integrated", 5171: "refining_integrated",
           5172: "refining_integrated", 4922: "midstream", 4923: "midstream", 4610: "midstream", 4612: "midstream", 4613: "midstream"}
EXCLUDE = {"BRK-B", "L"}                      # conglomerates filed under insurance SIC codes
EXTRA = {"res_prior": (["LiabilityForUnpaidClaimsAndClaimsAdjustmentExpenseIncurredClaimsPriorYears"], "annual"),
         "res_net": (["LiabilityForUnpaidClaimsAndClaimsAdjustmentExpenseNet", "LiabilityForClaimsAndClaimsAdjustmentExpense"], "instant", True),
         "impair": (["AssetImpairmentCharges", "GoodwillImpairmentLoss"], "annual", True)}

SIGNALS = {
    "insurers": {"loss_ratio_chg": -1, "combined_ratio": -1, "reserve_dev": -1, "prem_growth": 1, "inv_yield": 1, "roe": 1,
                 "bv_growth": 1, "pb": -1, "ey": 1, "leverage": -1},
    "reits": {"debt_assets": -1, "int_cover": 1, "debt_growth": -1, "ebitda_ev": 1, "ffo_yield": 1, "pb": -1, "payout": -1,
              "rev_growth": 1, "asset_growth": -1, "impair": -1},
    "energy": {"capex_da": -1, "asset_growth": -1, "sh_yield": 1, "fcf_yield": 1, "ey": 1, "net_debt_ebitda": -1, "roa": 1,
               "rev_growth": 1, "oil_beta_x_lev": -1},
    "semis": {"dio_chg": -1, "inv_vs_cogs": -1, "gm_chg": 1, "capex_int": -1, "capex_growth": -1, "rnd_int": 1, "rev_growth": 1,
              "fcf_yield": 1, "ey": 1},
    "biopharma": {"rnd_int": 1, "fcf_yield": 1, "ey": 1, "rev_growth": 1, "gm": 1, "goodwill_assets": -1, "debt_growth": -1,
                  "nme_12m": 1},
}
GROUPS = {
    "insurers": {"UNDERWRITING": ["loss_ratio_chg", "combined_ratio", "reserve_dev"], "QUALITY": ["roe", "bv_growth", "prem_growth"],
                 "VALUE": ["pb", "ey"], "BALANCE": ["leverage", "inv_yield"]},
    "reits": {"BALANCE": ["debt_assets", "int_cover", "debt_growth"], "VALUE": ["ebitda_ev", "ffo_yield", "pb"],
              "QUALITY": ["payout", "rev_growth", "asset_growth", "impair"]},
    "energy": {"DISCIPLINE": ["capex_da", "asset_growth", "sh_yield"], "VALUE": ["fcf_yield", "ey"],
               "BALANCE": ["net_debt_ebitda", "oil_beta_x_lev"], "QUALITY": ["roa", "rev_growth"]},
    "semis": {"CYCLE": ["dio_chg", "inv_vs_cogs", "gm_chg"], "INVEST": ["capex_int", "capex_growth", "rnd_int"],
              "VALUE": ["fcf_yield", "ey"], "GROWTH": ["rev_growth"]},
    "biopharma": {"PIPELINE": ["rnd_int", "nme_12m"], "VALUE": ["fcf_yield", "ey"], "QUALITY": ["gm", "rev_growth"],
                  "BALANCE": ["goodwill_assets", "debt_growth"]},
}
SELL_GROUPS = {"insurers": ["UNDERWRITING", "BALANCE"], "reits": ["BALANCE", "QUALITY"], "energy": ["BALANCE", "DISCIPLINE"],
               "semis": ["CYCLE", "INVEST"], "biopharma": ["BALANCE", "QUALITY"]}
BUY_GROUPS = {"insurers": ["VALUE", "QUALITY"], "reits": ["VALUE", "QUALITY"], "energy": ["VALUE", "DISCIPLINE"],
              "semis": ["VALUE", "CYCLE"], "biopharma": ["VALUE", "PIPELINE"]}


def universe(P: dict, F: dict, industry: str) -> tuple[pd.DataFrame, pd.Series]:
    sic = PV.sic_by_label(P)
    labs = [l for l in sic.index if sic[l] in SIC[industry] and l not in EXCLUDE]
    m = F["mask"].copy()
    keep = m.columns.isin(labs)
    m.loc[:, ~keep] = False
    return m, sic.reindex(labs).map(lambda s: SUBTYPE.get(int(s), industry))


def oil_monthly(me: pd.DatetimeIndex) -> pd.Series:
    """WTI spot (FRED DCOILWTICO) month-end, cached in HIST_DIR/macro; market data, known the next business day"""
    from .. import pit
    from . import macro as MC
    p = store.path("macro", "DCOILWTICO.json.gz")
    rows = store.read(p) if p.exists() and store.fresh(p, 7) else None
    if rows is None:
        obs = json.loads(pit._http(pit.FRED_OBS, {"series_id": "DCOILWTICO", "api_key": MC._key(), "file_type": "json",
                                                  "observation_start": "2005-01-01"}) or "{}").get("observations", [])
        rows = [[o["date"], float(o["value"])] for o in obs if o.get("value") not in (".", "", None)]
        store.write(p, rows)
    s = pd.Series({pd.Timestamp(d): v for d, v in rows}).sort_index()
    return s.resample("ME").last().reindex(me, method="ffill")


def fda_nme(me: pd.DatetimeIndex, labels: list[str]) -> tuple[pd.DataFrame, dict]:
    """count of original NDA/BLA approvals with chemical type 1 (new molecular entity) or original BLAs in the trailing 12
    months, by current sponsor name (openFDA drugsfda bulk file, HIST_DIR/fda). Caveat: the sponsor is today's application
    holder, so approvals of later-acquired companies are credited to the acquirer (look-ahead bias); exploratory only."""
    import io
    import zipfile
    import requests
    p = store.path("fda", "drugsfda.json.zip")
    if not p.exists():
        r = requests.get("https://download.open.fda.gov/drug/drugsfda/drug-drugsfda-0001-of-0001.json.zip", timeout=120)
        r.raise_for_status()
        p.write_bytes(r.content)
    z = zipfile.ZipFile(io.BytesIO(p.read_bytes()))
    data = json.loads(z.read(z.namelist()[0]))["results"]
    rows = []
    for a in data:
        sp = str(a.get("sponsor_name", "")).upper()
        for s in a.get("submissions", []) or []:
            if s.get("submission_type") == "ORIG" and s.get("submission_status") == "AP":
                cls = str(s.get("submission_class_code", ""))
                if cls == "TYPE 1" or str(a.get("application_number", "")).startswith("BLA"):
                    rows.append((sp, pd.Timestamp(s["submission_status_date"])))
    ev = pd.DataFrame(rows, columns=["sponsor", "date"])
    SPONSOR = {"PFE": "PFIZER", "MRK": "MERCK SHARP", "LLY": "ELI LILLY|LILLY", "ABBV": "ABBVIE", "BMY": "BRISTOL",
               "AMGN": "AMGEN", "GILD": "GILEAD", "REGN": "REGENERON", "VRTX": "VERTEX", "BIIB": "BIOGEN", "JNJ": "JANSSEN|JOHNSON",
               "CELG": "CELGENE", "ALXN": "ALEXION", "AGN": "ALLERGAN", "MRNA": "MODERNATX|MODERNA", "INCY": "INCYTE",
               "ZTS": "ZOETIS", "NKTR": "NEKTAR", "VTRS": "VIATRIS|MYLAN", "ABT": "ABBOTT"}
    out = pd.DataFrame(np.nan, index=me, columns=labels)
    hits = {}
    for lab, pat in SPONSOR.items():
        if lab not in labels:
            continue
        d = ev[ev["sponsor"].str.contains(pat, regex=True)]["date"]
        hits[lab] = int(len(d))
        out[lab] = [int(((d > t - pd.DateOffset(months=12)) & (d <= t)).sum()) for t in me]
    return out, {"approvals_mapped": hits, "n_events": int(len(ev))}


def build(industry: str, P: dict, F: dict, W: dict, X: dict, mcap: pd.DataFrame, rets: pd.DataFrame) -> dict:
    """raw signals (month x label) for one industry; W: wide PIT items; X: extra_pit frames"""
    me, cols = P["me"], P["uni"].columns
    z = pd.DataFrame(np.nan, index=me, columns=cols)
    g = lambda k: W.get(k, z)  # noqa: E731
    pos = lambda x: x.where(x > 0)  # noqa: E731
    yoy = lambda x: x / x.shift(12).where(x.shift(12) > 0) - 1  # noqa: E731
    mc = pos(mcap)
    debt, cash = g("debt_combined").fillna(0), g("cash").fillna(0)
    ev = pos(mc + debt - cash)
    rev, ni, eq, assets = pos(g("revenue")), g("net_income"), pos(g("equity")), pos(g("assets"))
    ebitda = g("operating_income") + g("da").fillna(0)
    S = {}
    if industry == "insurers":
        prem = pos(g("premiums"))
        lr = g("claims") / prem
        S["loss_ratio_chg"] = lr - lr.shift(12)
        S["combined_ratio"] = (g("claims") + g("acquisition_costs").fillna(0) + g("other_underwriting_expense").fillna(0)) / prem
        S["reserve_dev"] = X["res_prior"] / pos(X["res_net"])
        S["prem_growth"] = yoy(prem)
        S["inv_yield"] = g("investment_income") / assets
        S["roe"], S["bv_growth"], S["pb"], S["ey"] = ni / eq, yoy(eq), mc / eq, ni / mc
        S["leverage"] = g("liabilities") / eq
    elif industry == "reits":
        S["debt_assets"] = debt / assets
        S["int_cover"] = (g("operating_income") / pos(g("interest_expense"))).clip(-20, 50)
        S["debt_growth"] = yoy(pos(debt))
        S["ebitda_ev"], S["ffo_yield"], S["pb"] = ebitda / ev, (ni + g("da").fillna(0)) / mc, mc / eq
        S["payout"] = (g("dividends").abs() / pos(ni + g("da").fillna(0))).clip(upper=5)
        S["rev_growth"], S["asset_growth"] = yoy(rev), yoy(assets)
        S["impair"] = X["impair"].fillna(0).where(assets.notna()) / assets
    elif industry == "energy":
        S["capex_da"] = (g("capex").abs() / pos(g("da"))).clip(upper=10)
        S["asset_growth"] = yoy(assets)
        S["sh_yield"] = (g("dividends").abs().fillna(0) + g("buybacks").abs().fillna(0)) / mc
        S["fcf_yield"] = (g("ocf") - g("capex").abs()) / mc
        S["ey"], S["roa"], S["rev_growth"] = ni / mc, ni / assets, yoy(rev)
        S["net_debt_ebitda"] = ((debt - cash) / pos(ebitda)).clip(-5, 15)
        oil = oil_monthly(me).pct_change()
        o = pd.DataFrame(np.repeat(oil.values[:, None], rets.shape[1], 1), index=me, columns=rets.columns).where(rets.notna())
        rm = lambda x: x.rolling(36, min_periods=24).mean()  # noqa: E731
        beta = (rm(rets * o) - rm(rets) * rm(o)) / (rm(o * o) - rm(o) ** 2)
        lev = (debt / assets).rank(axis=1, pct=True)
        S["oil_beta_x_lev"] = beta.rank(axis=1, pct=True) * lev
    elif industry == "semis":
        cogs, inv = pos(g("cost_of_revenue")), g("inventory")
        dio = inv / cogs * 365
        S["dio_chg"] = dio - dio.shift(12)
        S["inv_vs_cogs"] = yoy(inv) - yoy(cogs)
        gm = g("gross_profit") / rev
        S["gm_chg"] = gm - gm.shift(12)
        S["capex_int"], S["capex_growth"] = g("capex").abs() / rev, yoy(pos(g("capex").abs()))
        S["rnd_int"], S["rev_growth"] = g("rnd") / rev, yoy(rev)
        S["fcf_yield"], S["ey"] = (g("ocf") - g("capex").abs()) / mc, ni / mc
    elif industry == "biopharma":
        S["rnd_int"], S["fcf_yield"], S["ey"] = g("rnd") / rev, (g("ocf") - g("capex").abs()) / mc, ni / mc
        S["rev_growth"], S["gm"] = yoy(rev), g("gross_profit") / rev
        S["goodwill_assets"], S["debt_growth"] = g("goodwill") / assets, yoy(pos(debt))
        S["nme_12m"] = X.get("nme_12m", z)
    return {k: v.reindex(index=me, columns=cols).replace([np.inf, -np.inf], np.nan) for k, v in S.items()}


def scores(industry: str, S: dict, mask: pd.DataFrame) -> dict:
    sg = SIGNALS[industry]
    R = {k: (sg[k] * S[k]).where(mask).rank(axis=1, pct=True) for k in sg if k in S}
    out = dict(R)
    mean = lambda fr: pd.concat(fr).groupby(level=0).mean().reindex(mask.index)  # noqa: E731
    for gname, ks in GROUPS[industry].items():
        fr = [R[k] for k in ks if k in R]
        if fr:
            out[gname] = mean(fr)
    out["SELL_SCORE"] = mean([out[x] for x in SELL_GROUPS[industry] if x in out])
    out["BUY_SCORE"] = mean([out[x] for x in BUY_GROUPS[industry] if x in out])
    out["ALL"] = mean([out[x] for x in GROUPS[industry] if x in out])
    return out
