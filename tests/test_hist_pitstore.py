import numpy as np
import pandas as pd

from compass.hist import pitstore as PS


def _raw():
    # obs Jan/Feb 2020; Jan first published 2020-02-07 as 100, revised 2020-03-06 to 101; Feb published 2020-03-06
    return pd.DataFrame({
        "obs_date": pd.to_datetime(["2020-01-01", "2020-01-01", "2020-02-01", "1990-01-01"]),
        "value": [100.0, 101.0, 102.0, 50.0],
        "realtime_start": pd.to_datetime(["2020-02-07", "2020-03-06", "2020-03-06", "2020-02-07"]),
        "realtime_end": pd.to_datetime(["2020-03-05", "2262-04-11", "2262-04-11", "2262-04-11"])})


def test_vintage_asof_never_uses_future():
    df = PS.build(_raw(), "X", "vintage")
    assert PS.asof(df, "2020-02-07").empty                       # release day itself: not yet (conservative +1bd)
    a = PS.asof(df, "2020-02-10")
    assert a.loc["2020-01-01"] == 100.0 and "2020-02-01" not in a.index
    b = PS.asof(df, "2020-03-31")
    assert b.loc["2020-01-01"] == 101.0 and b.loc["2020-02-01"] == 102.0
    for t in pd.date_range("2020-01-01", "2020-04-30"):
        assert (df[df["available_from"] <= t]["available_from"] <= t).all()


def test_first_release_and_backfill_flag():
    df = PS.build(_raw(), "X", "vintage")
    f = PS.first_release(df)
    assert f.loc["2020-01-01", "value"] == 100.0
    assert bool(f.loc["1990-01-01", "uncertain"]) and f.loc["1990-01-01", "available_from"] > pd.Timestamp("2020-02-07")
    assert df.loc[df["obs_date"] == "2020-01-01", "release_number"].tolist() == [1, 2]


def test_adding_future_vintages_does_not_change_the_past():
    r = _raw()
    extra = pd.DataFrame({"obs_date": pd.to_datetime(["2020-01-01"]), "value": [999.0],
                          "realtime_start": pd.to_datetime(["2021-07-30"]), "realtime_end": pd.to_datetime(["2262-04-11"])})
    a = PS.asof(PS.build(r, "X", "vintage"), "2020-12-31")
    b = PS.asof(PS.build(pd.concat([r, extra]), "X", "vintage"), "2020-12-31")
    pd.testing.assert_series_equal(a, b)


def test_market_convention_and_growth_same_vintage():
    m = pd.DataFrame({"obs_date": pd.to_datetime(["2020-01-03", "2020-01-06"]), "value": [1.0, np.nan],
                      "realtime_start": pd.to_datetime(["2026-01-01"] * 2), "realtime_end": pd.to_datetime(["2262-04-11"] * 2)})
    d = PS.build(m, "Y", "market", 1)
    assert PS.latest_known(d, "2020-01-06")[1] == 1.0               # Friday value known Monday
    assert PS.latest_known(d, "2020-01-07")[1] == 1.0               # a missing observation is not filled or zeroed
    assert PS.asof(d, "2020-01-07").isna().sum() == 1
    g = pd.DataFrame({"obs_date": pd.to_datetime(["2019-01-01", "2020-01-01", "2019-01-01"]), "value": [100.0, 110.0, 50.0],
                      "realtime_start": pd.to_datetime(["2019-02-01", "2020-02-01", "2020-02-01"]),
                      "realtime_end": pd.to_datetime(["2020-01-31", "2262-04-11", "2262-04-11"])})
    gd = PS.build(g, "Z", "vintage")
    assert abs(PS.growth_asof(gd, "2020-03-01", 12, log=False) - 1.2) < 1e-9   # re-based vintage: 110/50 from the same vintage
