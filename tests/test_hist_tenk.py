import numpy as np

from compass.hist import tenk as T

DOC = ("<html><body><p>Table of contents Item 1A. Risk Factors 10 Item 2. Properties 20</p>"
       "<p>Item 1A. Risk Factors</p><p>Our business faces competition from many firms. Demand may fall sharply in a "
       "recession and margins could decline.</p><p>Item 1B. Unresolved Staff Comments None.</p>"
       "<p>Item 7. Management's Discussion and Analysis Revenue grew because customers bought more products this year "
       "than last year.</p><p>Item 8. Financial Statements follow.</p></body></html>")


def test_clean_and_sections_skip_table_of_contents():
    t = T.clean(DOC)
    assert "<p>" not in t
    s1a = T.section(t, "1a")
    assert "competition" in s1a and "Properties 20" not in s1a
    assert "Revenue grew" in T.section(t, "7")


def test_similarity_identical_and_changed():
    a = T.features(T.clean(DOC))
    assert abs(T.cosine(a["all"], a["all"]) - 1) < 1e-9
    assert T.new_sent_share(a["1a"], a["1a"]) == 0
    b = T.features(T.clean(DOC.replace("Demand may fall sharply in a recession and margins could decline.",
                                       "A cyber attack could disrupt operations and expose customer data to theft.")))
    p = T.pair(b, a)
    assert p["cos_1a"] < 0.99 and p["new_1a"] > 0
    assert np.isnan(T.cosine({"n": 0, "h": np.array([], np.uint32), "c": np.array([], np.uint32)}, a["all"]))


def test_signals_pair_only_with_filing_9_to_15_months_earlier():
    f = T.features(T.clean(DOC))
    recs = [{"filed": "2018-02-01", **f}, {"filed": "2018-06-01", **f}, {"filed": "2019-02-15", **f}, {"filed": "2021-03-01", **f}]
    s = T.signals(recs)
    assert [x["filed"] for x in s] == ["2019-02-15"]                       # 2021 has no predecessor within 15 months
