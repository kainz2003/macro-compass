"""Phase B front end: the research layer is labelled everywhere, never actionable, and shown beside production."""
import json
import re
from datetime import datetime, timezone

import pytest

from tests.test_frontend import _page, browser, server, site  # noqa: F401  (module fixtures)
from tests.test_frontend_phase_a import _mock

VALIDATION = {   # labelled test fixture (the real file comes from python -m compass.company_ranking_validation)
    "layer": "research", "authorizes_trades": False, "universe": 132, "universe_type": "current-universe (survivorship-biased)", "costs": "none assumed",
    "window": {"first_evaluated_month": "2023-01-31", "last_month_end": "2026-11-30"}, "method": "fixture",
    "comparators": {"v1_partial": "production stock-v1 formula without analyst and regime inputs (no dated history)"},
    "ic": {m: {h: {"n": 41, "mean_ic": x, "nw_t": 2 * x / 0.05, "p_two_sided": 0.05} for h in ("1m", "3m", "6m")}
           for m, x in (("research", -0.05), ("v1_partial", 0.09), ("v2", 0.03))},
    "top10_minus_eligible_1m": {"research": {"annualised": -0.034}, "v1_partial": {"annualised": 0.127}, "v2": {"annualised": 0.039}},
    "agreement": {"mean_rank_corr_research_vs_v1_partial": 0.025, "mean_top10_overlap": 1.81},
    "replay_fidelity": {"replay_date": "2026-11-30", "spearman": 0.856, "both_eligible": 91, "top10_overlap": 6}}


@pytest.fixture(scope="module")
def research(site):
    from compass import company_ranking as C, forecast_contract as FC
    from compass.history import clean, write_json_atomic
    pub = C.public_ranking(C.rank(site))
    write_json_atomic(site / "research/research_ranking.json", clean(pub))
    write_json_atomic(site / "research/research_ranking_validation.json", VALIDATION)
    F = FC.build(site, now=datetime(2026, 12, 15, tzinfo=timezone.utc))
    write_json_atomic(site / "research/security_forecasts.json", clean(FC._round(F)))
    return pub


def test_research_ranking_page_is_labelled_and_not_actionable(server, browser, research):
    page, errs = _page(browser)
    page.goto(server + "/#/rranking")
    page.wait_for_selector("#rk-opps tbody tr", timeout=30000)
    v = page.inner_text("#view")
    assert "RESEARCH LAYER" in v and "Not actionable" in v and "cannot authorise a trade" in v
    assert page.locator("#rk-ladder td").count() == 7 and str(research["companies"]) in v
    vt = page.inner_text("#rk-valid")
    assert "Research ranking" in vt and "PRODUCTION" in vt and "-0.050" in vt and "0.090" in vt
    assert "NOT PASSED" in v and "risk forecast only" in v
    top = next(r for r in research["rows"] if r.get("rank") == 1)
    first = page.inner_text("#rk-opps tbody tr:first-child")
    assert top["ticker"] in first and "PRODUCTION" in page.inner_text("#rk-opps thead")
    assert page.locator("#view [data-decision], #view a[href*='desk']").count() == 0
    assert page.get_attribute("nav.sec a[data-s='markets']", "aria-current") == "page"
    assert page.get_attribute("#subnav a[href='#/rranking']", "aria-current") == "page"
    assert not re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}|\bUTC\b", v)
    assert not errs, errs


def test_security_research_panel_beside_production(server, browser, research):
    page, errs = _page(browser)
    t = next(r for r in research["rows"] if r.get("rank") and r.get("production"))["ticker"]
    page.goto(server + f"/#/stock/{t}")
    page.wait_for_selector("#research-panel", timeout=30000)
    p = page.inner_text("#research-panel")
    assert "RESEARCH LAYER" in p and "Not actionable" in p and "PRODUCTION" in p and "stock-v1" in p and "of 7" in p
    assert "signal gate not passed" in p


def test_coverage_funnel_and_command_centre_free_of_research(server, browser, research):
    page, errs = _page(browser)
    page.goto(server + "/#/coverage")
    page.wait_for_selector("#cov-funnel", timeout=30000)
    f = page.inner_text("#cov-funnel")
    assert "Economies: 30" in f and f"{research['companies']} ({research['eligible']})" in f
    _mock(page)
    page.goto(server + "/#/desk")
    page.wait_for_selector("#desk-proposals article", timeout=20000)
    assert "RESEARCH" not in page.inner_text("#view").upper().replace("RESEARCH MEMORY", "")


def test_pages_state_when_research_is_not_built(server, browser, research):
    page, errs = _page(browser)
    page.route("**/research/research_ranking.json", lambda r: r.fulfill(status=404, body="not found"))
    page.goto(server + "/#/rranking")
    page.wait_for_selector("text=has not been built", timeout=20000)
    text = page.inner_text("#view")
    assert "research workflow" in text and "python -m compass.company_ranking" not in text
