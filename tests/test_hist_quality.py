"""compass.hist.quality: offline tests."""
import numpy as np
import pandas as pd

from compass.hist import quality as Q


def test_exclusion_reasons():
    idx = pd.bdate_range("2015-01-01", "2016-12-30")
    adj = pd.DataFrame({"LIVE": 1.0, "LATE": np.nan, "GONE": 1.0}, idx)
    adj.loc[:"2016-01-04", "LATE"] = np.nan; adj.loc["2016-01-04":, "LATE"] = 1.0       # truncated vendor history
    adj.loc["2015-06-01":, "GONE"] = np.nan
    v = {"LATE": {"ok": False, "reasons": ["history starts 2016-01-04"]}, "BAD": {"ok": False, "reasons": ["name mismatch: x"]},
         "NONE": {"ok": False, "reasons": ["no overlapping Tiingo listing (master file)"]}}
    d = pd.Timestamp("2015-09-30")
    r = lambda t: Q.exclusion_reason(t, d, adj, v, {"LIVE"}, {"GONE": "2015-05-29"})  # noqa: E731
    assert [r(t) for t in ("LIVE", "LATE", "GONE", "BAD", "NONE", "WAIT")] == [
        None, "truncated_history", "exited_before_date", "identity_mismatch", "no_listing", "pending_download"]
    me = pd.DatetimeIndex([d])
    mem = pd.DataFrame(True, me, ["LIVE", "LATE", "GONE", "BAD"])
    ex = Q.rebalance_exclusions(mem, adj, v, {"LIVE"}, {"GONE": "2015-05-29"}, has_fund=pd.DataFrame(False, me, ["LIVE"]))
    row = ex.iloc[0]
    assert row.members == 4 and row.priced == 1 and row.identity_mismatch == 1 and row.no_fundamentals == 1
