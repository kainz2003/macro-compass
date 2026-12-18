import io
import zipfile

import numpy as np
import pandas as pd

from compass.hist import insider as N, rankbt as RB


def test_sector_code_examples():
    assert RB.sector_code(6798) == "REIT" and RB.sector_code(6022) == "FINL" and RB.sector_code(1311) == "ENRG"
    assert RB.sector_code(7372) == "TECH" and RB.sector_code(2834) == "HLTH" and RB.sector_code(4911) == "UTIL"
    assert RB.sector_code(1040) == "MATL" and RB.sector_code(None) is None


def test_stress_only_unverified_exits():
    idx = pd.date_range("2020-01-31", periods=3, freq="ME")
    r = pd.DataFrame({"A": [0.1, 0.05, np.nan], "B": [0.0, 0.02, np.nan]}, index=idx)
    d = {"A": ("2020-02-20", None), "B": ("2020-02-20", 0.0)}
    s = RB.stress_rets(r, d, "minus_100")
    assert s.at[idx[1], "A"] == -1.0 and s.at[idx[1], "B"] == 0.02
    assert abs(RB.stress_rets(r, d, "minus_30").at[idx[1], "A"] - (1.05 * 0.7 - 1)) < 1e-12


def test_buy_sell_detects_perfect_ranking():
    idx = pd.date_range("2015-01-31", periods=40, freq="ME")
    cols = [f"s{i}" for i in range(150)]
    rng = np.random.default_rng(1)
    s = pd.DataFrame(rng.normal(size=(40, 150)), idx, cols)
    out = RB.buy_sell(s, s * 0.01, "2015-01-01", 1)
    assert out["p_buy_beats_sell"]["level"] == 1.0 and out["share_months_spread_pos"] == 1.0
    null = RB.buy_sell(s, pd.DataFrame(rng.normal(size=(40, 150)), idx, cols), "2015-01-01", 1)
    assert abs(null["p_buy_beats_sell"]["level"] - 0.5) < 0.05


def test_insider_parse_and_point_in_time_signal():
    def tsv(rows):
        return "\n".join("\t".join(r) for r in rows)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("SUBMISSION.tsv", tsv([["ACCESSION_NUMBER", "FILING_DATE", "ISSUERCIK", "ISSUERTRADINGSYMBOL", "DOCUMENT_TYPE"],
                                          ["a1", "15-MAR-2020", "100", "XYZ", "4"], ["a2", "31-MAR-2020", "100", "XYZ", "4"]]))
        z.writestr("REPORTINGOWNER.tsv", tsv([["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"],
                                              ["a1", "1", "Director"], ["a2", "2", "Officer"]]))
        z.writestr("NONDERIV_TRANS.tsv", tsv([["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_DATE", "TRANS_SHARES", "TRANS_PRICEPERSHARE"],
                                              ["a1", "P", "12-MAR-2020", "100", "10"], ["a2", "P", "27-MAR-2020", "50", "9"],
                                              ["a2", "M", "27-MAR-2020", "50", "0"]]))
    df = N.parse(b.getvalue())
    assert set(df.code) == {"P"} and len(df) == 2
    df["value"], df["insider_role"] = df.shares * df.price, True
    me = pd.DatetimeIndex(["2020-03-31", "2020-04-30"])
    S = N.signals(df, {"XYZ": {"cik": 100}}, ["XYZ"], me)
    assert S["cluster_buy"].at[me[0], "XYZ"] == 1          # the 31 Mar filing is not usable on 31 Mar
    assert S["cluster_buy"].at[me[1], "XYZ"] == 2
