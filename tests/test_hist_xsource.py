"""compass.hist.xsource: offline tests."""
import pandas as pd

from compass.hist import xsource as X


def test_raw_close_unadjusts_yahoo_rows_only():
    g = pd.DataFrame({"date": pd.to_datetime(["2012-09-19", "2014-06-09", "2020-08-31", "2021-01-04"]),
                      "close": [25.075, 23.0, 129.0, 130.0], "stock_splits": [0, 7.0, 4.0, 0], "source": ["yahoo"] * 4})
    r = X.raw_close(g)
    assert abs(r.iloc[0] - 25.075 * 28) < 1e-9 and abs(r.iloc[1] - 23.0 * 4) < 1e-9 and r.iloc[3] == 130.0
    g["source"] = "tiingo"
    assert (X.raw_close(g) == g["close"]).all()


def test_canonical_and_snap_on():
    assert X.canonical({"FB", "KFT", "AAPL"}, {"FB": "META", "KFT": "MDLZ"}) == {"META", "MDLZ", "AAPL"}
    s = pd.Series([{"A"}, {"A", "B"}], index=pd.to_datetime(["2010-01-04", "2011-01-03"]))
    assert X.snap_on(s, "2010-06-30") == {"A"} and X.snap_on(s, "2009-01-01") is None
    assert X.base("GENZ-201104") == "GENZ" and X.base("BF-B") == "BF-B"


def test_crosswalk_needs_overlap():
    jm = pd.DataFrame({"ticker": ["AGN-201503", "AGN"], "start": pd.to_datetime(["2001-01-02", "2015-03-23"]),
                       "end": pd.to_datetime(["2015-03-17", "2020-05-11"])})
    m = {"intervals": {"AGN": [["1998-01-02", "2015-03-17"]], "ACT": [["2012-10-01", "2015-06-15"]]}}
    cw = X.crosswalk(jm, m, {}, "2009-01-01")
    assert cw == {"AGN-201503": "AGN"}        # the 2015-2020 Allergan plc label has no overlapping interval of ours
