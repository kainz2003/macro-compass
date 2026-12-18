"""Research-only bank specialist data: FDIC BankFind (Call Report) financials aggregated to the holding company that
owned each bank in that quarter (RSSDHCR as reported for the quarter), mapped to S&P 500 labels.

Point in time: a quarter's Call Report is used only from the first month end >= quarter end + 60 days (filing is due
30-35 days after quarter end; FFIEC bulk posting about 45 days). Caveat: the API serves current (possibly amended)
values, not first releases; amendments are rare but this is recorded as a limitation. Amounts are USD thousands;
YTD income items are de-cumulated by quarter.
"""
from __future__ import annotations

import logging
import time

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger("compass")
API = "https://api.fdic.gov/banks/financials"
FIELDS = ["CERT", "REPDTE", "RSSDHCR", "NAMEHCR", "NAMEFULL", "ASSET", "DEP", "DEPUNA", "BRO", "OTHBFHLB", "EDEPDOMQ",
          "NCLNLS", "NALNLS", "P3ASSET", "NTLNLS", "ELNATR", "LNATRES", "LNLSGR", "RBCT1J", "RBC1RWAJ", "RBC1AAJ", "NIMY",
          "ROA", "SCHA", "SCHF", "SCAA", "SCAF", "LNRENRES", "LNREMULT", "LNRECONS", "LNRE", "INTINC", "EINTEXP", "EQ",
          "INTAN", "ASSTLT", "NETINC"]
YTD = ["NTLNLS", "ELNATR", "INTINC", "EINTEXP", "NETINC"]
AVAIL_DAYS = 60


def quarters(start: str = "1995-03-31", end: str | None = None) -> list[pd.Timestamp]:
    return list(pd.date_range(start, end or pd.Timestamp.today(), freq="QE"))


def download(start: str = "1995-03-31") -> pd.DataFrame:
    """one cached raw file per quarter (banks with assets >= $1bn); an empty quarter is not cached"""
    import requests
    s = requests.Session()
    for q in quarters(start):
        p = store.path("fdic", f"fin_{q:%Y%m%d}.pkl.gz")
        if p.exists():
            continue
        params = {"filters": f"REPDTE:{q:%Y%m%d} AND ASSET:[1000000 TO *]", "fields": ",".join(FIELDS), "limit": 10000}
        for i in range(3):
            try:
                r = s.get(API, params=params, timeout=120, headers={"User-Agent": "macro-compass-research"})
                if r.status_code == 200:
                    rows = [x["data"] for x in r.json().get("data", [])]
                    if rows:
                        pd.to_pickle(pd.DataFrame(rows), p)
                    break
            except requests.RequestException as e:
                log.warning("FDIC %s attempt %s: %s", q.date(), i + 1, e)
            time.sleep(3 * (i + 1))
        time.sleep(0.5)
    files = sorted(store.path("fdic", "x").parent.glob("fin_*.pkl.gz"))
    return pd.concat([pd.read_pickle(f) for f in files], ignore_index=True)


def holding_panel(raw: pd.DataFrame) -> pd.DataFrame:
    """bank rows -> (RSSDHCR, quarter) sums; banks without a holding company keep their own CERT as the key"""
    d = raw.copy()
    d["q"] = pd.to_datetime(d["REPDTE"])
    for c in FIELDS[5:]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.sort_values(["CERT", "q"])
    pq = d.groupby("CERT")["q"].shift(1)
    contiguous = (pq + pd.offsets.QuarterEnd(1)) == d["q"]            # prior quarter on file (banks enter at the $1bn cut)
    for c in YTD:                                                     # year-to-date -> quarterly flow
        prev = d.groupby("CERT")[c].shift(1).where(contiguous)
        d[c + "_Q"] = np.where(d["q"].dt.quarter == 1, d[c], d[c] - prev)
    d["key"] = np.where(d["RSSDHCR"].astype(str).str.strip().isin(["", "0", "None", "nan"]), "C" + d["CERT"].astype(str), d["RSSDHCR"].astype(str))
    w = d["ASSET"]
    for c in ("RBC1RWAJ", "RBC1AAJ", "NIMY", "ROA"):                  # ratios: asset-weighted over banks reporting them
        d[c + "_w"] = d[c] * w
        d[c + "_a"] = w.where(d[c].notna())
    sums = [c for c in FIELDS[5:] if c not in ("RBC1RWAJ", "RBC1AAJ", "NIMY", "ROA")] + [c + "_Q" for c in YTD] + \
           [c + "_w" for c in ("RBC1RWAJ", "RBC1AAJ", "NIMY", "ROA")] + [c + "_a" for c in ("RBC1RWAJ", "RBC1AAJ", "NIMY", "ROA")]
    d["NAMEHCR"] = d["NAMEHCR"].where(d["NAMEHCR"].astype(str).str.strip().isin(["", "None", "nan"]) == False, d["NAMEFULL"])
    g = d.groupby(["key", "q"])
    out = g[sums].sum(min_count=1)
    for c in ("RBC1RWAJ", "RBC1AAJ", "NIMY", "ROA"):
        out[c] = out[c + "_w"] / out[c + "_a"]
    out["n_banks"] = g.size()
    out["name"] = g["NAMEHCR"].last()
    return out.drop(columns=[c + s for c in ("RBC1RWAJ", "RBC1AAJ", "NIMY", "ROA") for s in ("_w", "_a")]).reset_index()


# Reviewed S&P 500 bank labels -> (subtype, top-tier holding-company name regex, no-holding-company charter name regex).
# Built from Wikipedia/Johnbrick label names and FDIC NAMEHCR/NAMEFULL; pre-2000 labels without a Wikipedia name were named
# by the analyst from the ticker and then verified against FDIC names and membership end dates (see INDUSTRY_ALPHA.md).
RULES = {
    'ASO-200611': ('commercial', '^AMSOUTH', None),
    'BAC': ('commercial', '^NATIONSBANK|^BANK OF AMERICA CORP|^BANKAMERICA CORP', None),
    'BAC-199809': ('commercial', '^BANKAMERICA CORP', None),
    'BBI-199801': ('commercial', '^BARNETT', None),
    'BKB-199909': ('commercial', '^BANKBOSTON|^BANK OF BOSTON', None),
    'BOAT-199701': ('commercial', '^BOATMEN', None),
    'C': ('commercial', '^CITIGROUP|^TRAVELERS GROUP', None),
    'C-199811': ('commercial', '^CITICORP', None),
    'CBH-200803': ('commercial', '^COMMERCE BCORP', '^COMMERCE BANK, N\\.?A\\.?$|^COMMERCE BANK/'),
    'CBSS-200709': ('commercial', '^COMPASS BANCSHARES', None),
    'CFG': ('commercial', '^CITIZENS FINANCIAL GROUP|^RBS CITIZENS', None),
    'CFL-199804': ('commercial', '^CORESTATES', None),
    'CMA': ('commercial', '^COMERICA', None),
    'CMB-199603': ('commercial', '^CHASE MANHATTAN CORP', None),
    'FBF-200403': ('commercial', '^FLEET', None),
    'FHN': ('commercial', '^FIRST TENNESSEE NATIONAL|^FIRST HORIZON', None),
    'FITB': ('commercial', '^FIFTH THIRD', None),
    'FRC': ('commercial', '^FIRST REPUBLIC BANCORP', '^FIRST REPUBLIC BANK$'),
    'HBAN': ('commercial', '^HUNTINGTON BANCSHARES', None),
    'I-199603': ('commercial', '^FIRST INTERSTATE BCORP', None),
    'JPM': ('commercial', '^JPMORGAN CHASE|^CHASE MANHATTAN CORP|^CHEMICAL BANKING', None),
    'JPM-200012': ('commercial', '^J P MORGAN', None),
    'KEY': ('commercial', '^KEYCORP', None),
    'MI-201107': ('commercial', '^MARSHALL&ILSLEY', None),
    'MTB': ('commercial', '^M&T BANK|^FIRST EMPIRE STATE', None),
    'MTL-199909': ('commercial', '^MERCANTILE BCORP', None),
    'NCC-200812': ('commercial', '^NATIONAL CITY CORP', None),
    'NFB-200611': ('commercial', '^NORTH FORK', None),
    'OK-200104': ('commercial', '^OLD KENT', None),
    'ONE-200406': ('commercial', '^BANK ONE CORP|^BANC ONE', None),
    'PNC': ('commercial', '^PNC', None),
    'RF': ('commercial', '^REGIONS FINANCIAL', None),
    'RNB-199912': ('commercial', '^SABAN SA|^REPUBLIC NEW YORK', None),
    'SBNY': ('commercial', None, '^SIGNATURE BANK$'),
    'SIVB': ('commercial', '^SVB FINANCIAL|^SILICON VALLEY BANCSHARES', None),
    'SNV': ('commercial', '^SYNOVUS|^TB&C BANCSHARES', None),
    'SOTR-200410': ('commercial', '^SOUTHTRUST', None),
    'STI-201912': ('commercial', '^SUNTRUST', None),
    'SUB-200102': ('commercial', '^SUMMIT BCORP|^UJB FINANCIAL', None),
    'TFC': ('commercial', '^SOUTHERN NATIONAL CORP|^BB&T|^TRUIST', None),
    'UPC-200406': ('commercial', '^UNION PLANTERS', None),
    'USB': ('commercial', '^FIRSTAR|^U S BCORP|^STAR BANC', None),
    'USB-200102': ('commercial', '^U S BCORP|^FIRST BANK SYSTEM', None),
    'USBC-199708': ('commercial', '^U S BCORP', None),
    'WB-200108': ('commercial', '^WACHOVIA CORP', None),
    'WB-200812': ('commercial', '^FIRST UNION|^WACHOVIA CORP', None),
    'WFC': ('commercial', '^NORWEST|^WELLS FARGO', None),
    'WFC-199811': ('commercial', '^WELLS FARGO', None),
    'ZION': ('commercial', '^ZIONS', '^ZIONS BANCORPORATION'),
    'AHM-199810': ('thrift', '^H F AHMANSON|^AHMANSON', '^HOME SAVINGS OF AMERICA'),
    'CF-200408': ('thrift', '^CHARTER ONE', '^CHARTER ONE BANK'),
    'CFC-200806': ('thrift', '^COUNTRYWIDE', '^COUNTRYWIDE BANK'),
    'GDW-200609': ('thrift', '^GOLDEN WEST', '^WORLD SAVINGS'),
    'GWF-199707': ('thrift', '^GREAT WESTERN FIN', '^GREAT WESTERN BANK, A FSB'),
    'HCBK-201510': ('thrift', '^HUDSON CITY', '^HUDSON CITY SAVINGS'),
    'PBCT': ('thrift', '^PEOPLES UNITED FIN|^PEOPLE.S UNITED FIN', '^PEOPLE.S UNITED BANK|^PEOPLES UNITED BANK'),
    'SOV-200901': ('thrift', '^SOVEREIGN BCORP', '^SOVEREIGN BANK'),
    'WAMUQ-201203': ('thrift', '^WASHINGTON MUTUAL', '^WASHINGTON MUTUAL'),
    'BNY': ('custody', '^BANK OF NEW YORK|^BANK OF NY MELLON', None),
    'BT-199906': ('custody', '^BANKERS TRUST', None),
    'MEL-200706': ('custody', '^MELLON', None),
    'NTRS': ('custody', '^NORTHERN TRUST', None),
    'STT': ('custody', '^STATE STREET', None),
    'COF': ('card', '^CAPITAL ONE', '^CAPITAL ONE'),
    'DFS': ('card', '^DISCOVER FIN|^MORGAN STANLEY DEAN WITTER', '^DISCOVER BANK'),
    'SYF': ('card', '^SYNCHRONY', '^SYNCHRONY BANK'),
    'KRB-200512': ('card', '^MBNA', '^MBNA AMERICA'),
    'PVN-200509': ('card', '^PROVIDIAN', '^PROVIDIAN'),
    'HI-200303': ('card', '^HOUSEHOLD INT', '^HOUSEHOLD BANK'),
}
# where a name regex is ambiguous across a merger, the top-tier RSSD ids are fixed explicitly (with validity)
KEYS = {'BAC-199809': ['1026016'], 'JPM': ['1039502'], 'USB': ['2724645', '1119794'], 'USB-200102': ['1119794'], 'WB-200812': ['1073551'],
        'WFC': ['1120754'], 'WFC-199811': ['1027095'], 'BAC': ['1073757']}
KEY_WINDOW = {('USB', '2724645'): ('1990-01-01', '2000-12-31'), ('USB', '1119794'): ('2001-01-01', '2100-01-01'),
              ('USB-200102', '1119794'): ('1990-01-01', '2000-12-31')}
FLOW = ["NTLNLS_Q", "ELNATR_Q", "INTINC_Q", "EINTEXP_Q", "NETINC_Q"]
RATIO = ("RBC1RWAJ", "RBC1AAJ", "NIMY", "ROA")


def _prep(raw: pd.DataFrame) -> pd.DataFrame:
    d = raw.copy()
    d["q"] = pd.to_datetime(d["REPDTE"])
    d["CERT"] = d["CERT"].astype(int)
    for c in FIELDS[5:]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["hc"] = d["RSSDHCR"].fillna("").astype(str).str.strip().replace({"0": "", "None": "", "nan": ""})
    d = d.sort_values(["CERT", "q"])
    pq = d.groupby("CERT")["q"].shift(1)
    contiguous = (pq + pd.offsets.QuarterEnd(1)) == d["q"]
    for c in YTD:
        prev = d.groupby("CERT")[c].shift(1).where(contiguous)
        d[c + "_Q"] = np.where(d["q"].dt.quarter == 1, d[c], d[c] - prev)
    return d


def lead_charters(d: pd.DataFrame, members: pd.DataFrame, labels=None) -> pd.DataFrame:
    """per (label, quarter) the lead bank charter: the largest charter whose top-tier holding company matches the label's
    reviewed rule in that quarter (or a no-holding-company charter matching its name rule). Quarters with no match keep the
    previous lead charter only while that charter has no holding company or one not claimed by another label (e.g. M&T
    2003-10 under Allied Irish Banks as top tier)."""
    rows = []
    claimed = {}
    for lab, (typ, hre, bre) in RULES.items():
        if labels is not None and lab not in labels:
            continue
        m = members[lab]
        idx = m[m].index
        a0, a1 = idx.min() - pd.DateOffset(years=3), idx.max()
        w = d[(d["q"] >= a0) & (d["q"] <= a1)]
        if lab in KEYS:
            sel = w["hc"].isin(KEYS[lab])
            for (l2, k), (f, t) in KEY_WINDOW.items():
                if l2 == lab:
                    sel &= ~((w["hc"] == k) & ~w["q"].between(f, t))
        else:
            sel = w["NAMEHCR"].astype(str).str.upper().str.contains(hre, regex=True) if hre else pd.Series(False, index=w.index)
        if bre:
            sel |= (w["hc"] == "") & w["NAMEFULL"].astype(str).str.upper().str.contains(bre, regex=True)
        g = w[sel]
        for q, gg in g.groupby("q"):
            top = gg.loc[gg["ASSET"].idxmax()]
            rows.append((lab, typ, q, int(top["CERT"]), top["hc"], "rule"))
            if top["hc"]:
                claimed.setdefault(q, {})[top["hc"]] = lab
    out = pd.DataFrame(rows, columns=["label", "type", "q", "cert", "hc", "how"])
    fill = []
    qs = sorted(d["q"].unique())
    by = d.set_index(["CERT", "q"])
    for lab, g in out.groupby("label"):
        m = members[lab]
        idx = m[m].index
        have = dict(zip(g["q"], g["cert"]))
        last = None
        for q in qs:
            if q < idx.min() - pd.DateOffset(years=3) or q > idx.max():
                continue
            if q in have:
                last = have[q]
                continue
            if last is None or (last, q) not in by.index:
                continue
            hc = by.loc[(last, q), "hc"]
            hc = hc.iloc[0] if isinstance(hc, pd.Series) else hc
            if hc and claimed.get(q, {}).get(hc, lab) != lab:
                continue
            fill.append((lab, g["type"].iloc[0], q, last, hc, "carried"))
    out = pd.concat([out, pd.DataFrame(fill, columns=out.columns)], ignore_index=True)
    return out.sort_values(["label", "q"]).reset_index(drop=True)


def label_panel(d: pd.DataFrame, leads: pd.DataFrame) -> pd.DataFrame:
    """(label, quarter) sums over every charter under the lead charter's top-tier holding company that quarter (or the
    lead charter alone when it has no holding company); ratios asset-weighted over reporting charters"""
    parts = []
    hc_rows = d[d["hc"] != ""].set_index(["hc", "q"]).sort_index()
    cert_rows = d.set_index(["CERT", "q"]).sort_index()
    for r in leads.itertuples():
        try:
            g = hc_rows.loc[(r.hc, r.q)] if r.hc else cert_rows.loc[[(r.cert, r.q)]]
        except KeyError:
            continue
        g = g if isinstance(g, pd.DataFrame) else g.to_frame().T
        s = {c: pd.to_numeric(g[c], errors="coerce").sum(min_count=1) for c in FIELDS[5:] if c not in RATIO}
        s.update({c: pd.to_numeric(g[c], errors="coerce").sum(min_count=1) for c in FLOW})
        a = pd.to_numeric(g["ASSET"], errors="coerce")
        for c in RATIO:
            v = pd.to_numeric(g[c], errors="coerce")
            s[c] = float((v * a).sum() / a[v.notna()].sum()) if v.notna().any() else np.nan
        s.update(label=r.label, type=r.type, q=r.q, n_charters=len(g), how=r.how)
        parts.append(s)
    return pd.DataFrame(parts)


# a priori direction: +1 = higher is better (BUY side), -1 = higher is worse (SELL side)
SIGNS = {"f_unins": -1, "f_brokered": -1, "f_fhlb": -1, "f_depgr": 1, "f_depcost": -1, "f_depcost_chg": -1,
         "c_npl": -1, "c_npl_chg": -1, "c_early": -1, "c_nco": -1, "c_prov": -1, "c_cover": 1, "c_cre": -1, "c_constr": -1,
         "c_loangr": -1, "k_t1": 1, "k_lev": 1, "k_tce": 1, "k_unreal": 1, "k_htm_unreal": 1, "r_longasset": -1,
         "p_nim": 1, "p_roa": 1, "p_roe": 1}
GROUPS = {"FUNDING": ["f_unins", "f_brokered", "f_fhlb", "f_depcost_chg"],
          "CREDIT": ["c_npl_chg", "c_early", "c_nco", "c_cre", "c_loangr", "c_cover"],
          "CAPITAL": ["k_tce", "k_t1", "k_unreal"], "PROFIT": ["p_roa", "p_nim"]}
COMPOSITES = {"SELL_FRAGILITY": ["FUNDING", "CREDIT", "CAPITAL"], "BUY_STRENGTH": ["CREDIT", "CAPITAL", "PROFIT"],
              "ALL": ["FUNDING", "CREDIT", "CAPITAL", "PROFIT"]}


def signals(lp: pd.DataFrame) -> pd.DataFrame:
    """(label, q) bank fundamentals -> raw signals (ratios; 4-quarter changes within label)"""
    d = lp.sort_values(["label", "q"]).copy()
    div = lambda a, b: a / b.where(b > 0)  # noqa: E731
    tang = d["EQ"] - d["INTAN"]
    d["f_unins"] = div(d["DEPUNA"], d["DEP"])
    d["f_brokered"] = div(d["BRO"], d["DEP"])
    d["f_fhlb"] = div(d["OTHBFHLB"], d["ASSET"])
    d["f_depcost"] = div(d["EDEPDOMQ"] * 4, d["DEP"])
    d["c_npl"] = div(d["NCLNLS"], d["LNLSGR"])
    d["c_early"] = div(d["P3ASSET"], d["LNLSGR"])
    d["c_nco"] = div(d["NTLNLS_Q"] * 4, d["LNLSGR"])
    d["c_prov"] = div(d["ELNATR_Q"] * 4, d["LNLSGR"])
    d["c_cover"] = div(d["LNATRES"], d["NCLNLS"]).clip(upper=20)
    d["c_cre"] = div(d["LNRENRES"] + d["LNREMULT"] + d["LNRECONS"], d["EQ"])
    d["c_constr"] = div(d["LNRECONS"], d["EQ"])
    d["k_t1"], d["k_lev"] = d["RBC1RWAJ"], d["RBC1AAJ"]
    d["k_tce"] = div(tang, d["ASSET"] - d["INTAN"])
    d["k_unreal"] = div((d["SCHF"] - d["SCHA"]).fillna(0) + (d["SCAF"] - d["SCAA"]).fillna(0), tang)
    d["k_htm_unreal"] = div(d["SCHF"] - d["SCHA"], tang)
    d["r_longasset"] = div(d["ASSTLT"], d["ASSET"])
    d["p_nim"], d["p_roa"] = d["NIMY"], d["ROA"]
    d["p_roe"] = div(d["NETINC_Q"] * 4, d["EQ"])
    prior = d.set_index(["label", "q"])
    key = pd.MultiIndex.from_arrays([d["label"], d["q"] - pd.offsets.QuarterEnd(4)])

    def lag4(c):                                                      # value exactly four quarters earlier, else NaN
        return pd.Series(prior[c].reindex(key).values, index=d.index)
    d["f_depgr"] = div(d["DEP"], lag4("DEP")) - 1
    d["c_loangr"] = div(d["LNLSGR"], lag4("LNLSGR")) - 1
    prior = d.set_index(["label", "q"])
    d["c_npl_chg"] = d["c_npl"] - lag4("c_npl")
    d["f_depcost_chg"] = d["f_depcost"] - lag4("f_depcost")
    return d[["label", "type", "q", "ASSET"] + list(SIGNS)]


def signed_rank(x: pd.DataFrame, sign: int, mask: pd.DataFrame) -> pd.DataFrame:
    return (sign * x).where(mask).rank(axis=1, pct=True)


def composites(M: dict, mask: pd.DataFrame) -> dict:
    """M: signal -> month x label (PIT). Returns signed ranks per signal, group scores and composite scores (mean of
    available signed ranks; higher = better)"""
    R = {k: signed_rank(M[k], SIGNS[k], mask) for k in SIGNS}
    out = dict(R)
    for gname, ks in GROUPS.items():
        out[gname] = pd.concat([R[k] for k in ks]).groupby(level=0).mean().reindex(mask.index)
    for cname, gs in COMPOSITES.items():
        out[cname] = pd.concat([out[g] for g in gs]).groupby(level=0).mean().reindex(mask.index)
    return out
