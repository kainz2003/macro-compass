"""compass.hist.macro: offline (fake FRED)."""
import json

import pandas as pd

from compass.hist import macro as MA


def _fake(series_obs):
    def get(url, params):
        if url.endswith("vintagedates"):
            return json.dumps({"vintage_dates": ["2011-05-25"] if params["series_id"] == "NFCI" else ["1990-01-01"]})
        v = params["realtime_end"]
        return json.dumps({"observations": [{"date": d, "value": str(x)} for d, x, known in series_obs.get(params["series_id"], []) if known <= v]})
    return get


def test_vintage_as_of_t_minus_1_and_no_request_before_first_vintage(tmp_path, monkeypatch):
    monkeypatch.setenv("HIST_DIR", str(tmp_path)); monkeypatch.setenv("FRED_API_KEY", "x"); monkeypatch.setattr(MA, "PAUSE", 0)
    obs = {"PAYEMS": [("2020-01-01", 100.0, "2020-02-07"), ("2020-02-01", 101.0, "2020-03-06"), ("2020-03-01", 99.0, "2020-04-03")],
           "NFCI": [("2011-06-03", -0.5, "2011-06-08")]}
    dates = pd.DatetimeIndex(["2010-06-30", "2020-04-03"])
    v = MA.vintages(dates, get=_fake(obs))
    assert v["payems"][pd.Timestamp("2020-04-03")]["value"].tolist() == [100.0, 101.0]   # March released ON t: not used
    assert list(v["nfci"]) == [pd.Timestamp("2020-04-03")]                                  # 2010: before the first vintage


def test_regimes_missing_input_stays_missing():
    st = pd.DataFrame({"infl_yoy": [0.04, None], "infl_yoy_6m_ago": [0.03, 0.02], "indpro_yoy": [0.01, 0.02], "indpro_yoy_6m_ago": [0.0, 0.03],
                       "curve_10y3m": [-0.1, 1.0], "baa10y": [3.0, 2.0], "baa10y_5y_median": [2.5, 2.5], "sahm": [0.1, 0.5],
                       "nfci": [-0.3, -0.5], "nfci_13w_ago": [-0.4, -0.4], "vix": [30, 15], "real_policy": [1.0, None]},
                      index=pd.to_datetime(["2020-01-31", "2020-02-28"]))
    r = MA.regimes(st)
    assert r.loc["2020-01-31", "inflation_rising"] == 1 and pd.isna(r.loc["2020-02-28", "inflation_rising"])
    assert r.loc["2020-01-31", "curve_inverted"] == 1 and r.loc["2020-02-28", "labour_weakening"] == 1
