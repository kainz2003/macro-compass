"""compass.hist.actions: offline tests."""
import numpy as np
import pandas as pd

from compass.hist import actions as A

M = {"names": {"CELG": "Celgene Corp", "BMY": "Bristol-Myers Squibb", "TWTR": "Twitter, Inc.", "AET": "Aetna Inc", "CVS": "CVS Health"},
     "changes": [{"date": "2019-11-21", "removed": "CELG", "removed_name": "Celgene", "reason": "Bristol-Myers Squibb acquired Celgene."},
                 {"date": "2022-11-01", "removed": "TWTR", "removed_name": "Twitter", "reason": "Twitter was acquired by Elon Musk."},
                 {"date": "2023-03-15", "removed": "SIVB", "removed_name": "SVB Financial", "reason": "FDIC placed SVB Financial main subsidiary into receivership."},
                 {"date": "2020-01-02", "removed": "OLD", "removed_name": "Old Co", "reason": "Market capitalization changes."}]}


def _s(start, end, v=10.0):
    return pd.Series(v, pd.bdate_range(start, end))


def test_parse_reason_only_about_removed_company():
    assert A.parse_reason("Bristol-Myers Squibb acquired Celgene.", "Celgene")["acquirer"] == "Bristol-Myers Squibb"
    assert A.parse_reason("Celgene acquired Juno.", "Celgene")["kind"] == "other"         # removed co. is the buyer
    assert A.parse_reason("X was acquired by a consortium.", "X")["private_buyer"]
    assert A.parse_reason("FDIC placed SVB into receivership.", "SVB")["kind"] == "bankruptcy"


def test_classify_stock_cash_bankruptcy_still_listed():
    yes = lambda *a: {"status": "ok", "filings": 3, "by_acquirer": 2, "example": "BRISTOL MYERS SQUIBB CO (BMY)"}
    no = lambda *a: {"status": "ok", "filings": 5, "by_acquirer": 0, "example": None}
    idx_end = "2026-12-17"
    a = A.classify(M, "CELG", _s("2019-01-01", "2019-11-20").reindex(pd.bdate_range("2019-01-01", idx_end)), None, yes)
    assert a["event"] == "stock_acquisition" and a["successor"] == "BMY" and a["resolution"] == "successor-linked"
    t = A.classify(M, "TWTR", _s("2022-01-03", "2022-10-27").reindex(pd.bdate_range("2022-01-03", idx_end)), None, no)
    assert t["event"] == "cash_acquisition" and t["resolution"] == "inferred"
    b = A.classify(M, "SIVB", _s("2022-01-03", "2023-09-29").reindex(pd.bdate_range("2022-01-03", idx_end)), {"tiingo": "SIVBQ"}, no)
    assert b["event"] == "bankruptcy" and b["resolution"] == "unresolved"
    s = A.classify(M, "OLD", _s("2019-01-01", idx_end), None, no)
    assert s["event"] == "still_listed"
    u = A.classify(M, "OLD", _s("2019-01-01", "2020-01-10").reindex(pd.bdate_range("2019-01-01", idx_end)), None, no)
    assert u["event"] == "unknown_exit" and u["resolution"] == "unresolved"


def test_treat_links_successor_and_sets_delist_returns():
    idx = pd.bdate_range("2019-11-01", "2019-12-31")
    adj = pd.DataFrame({"CELG": np.nan, "BMY": np.linspace(50, 60, len(idx)), "TWTR": np.nan}, idx)
    adj.loc[:"2019-11-20", "CELG"] = 100.0
    adj.loc[:"2019-11-15", "TWTR"] = 40.0
    acts = {"CELG": {"event": "stock_acquisition", "resolution": "successor-linked", "successor": "BMY", "last_traded": "2019-11-20"},
            "TWTR": {"event": "cash_acquisition", "resolution": "inferred", "last_traded": "2019-11-15"}}
    out, delist, exits = A.treat(adj, acts)
    r_celg = out["CELG"].iloc[-1] / 100.0
    r_bmy = adj["BMY"].iloc[-1] / adj.at[pd.Timestamp("2019-11-20"), "BMY"]
    assert abs(r_celg - r_bmy) < 1e-12 and "CELG" not in delist and exits["CELG"] == "2019-11-20"
    assert delist["TWTR"] == ("2019-11-15", 0.0)


def test_exit_long_after_removal_is_outside_every_horizon():
    no = lambda *a: {"status": "ok", "filings": 0, "by_acquirer": 0, "example": None}
    s = _s("2019-01-01", "2024-11-07").reindex(pd.bdate_range("2019-01-01", "2026-12-17"))
    assert A.classify(M, "SIVB", s, {"tiingo": "SIVBQ"}, no)["event"] == "exit_after_horizon"
    assert A.parse_reason("ANDV was acquired by Marathon Petroleum.", "Andeavor", "ANDV")["acquirer"] == "Marathon Petroleum"
    assert A.parse_reason("Schlumberger acquired Cameron.", "Cameron International", "CAM")["kind"] == "acquisition"
