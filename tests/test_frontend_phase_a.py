"""Phase A front end on the release baseline: IBKR read-only portfolio (completeness, freshness, no writes, protection),
Command centre actionable vs blocked separation, Eastern Time display, global search and universe security pages."""
import json
import re

from tests.test_frontend import _page, browser, server, site  # noqa: F401  (module fixtures)

STATE = {"broker": {"at": "2026-01-02T21:00:00Z", "source": "ibkr (paper)", "account_id_masked": "DU***",
                    "account": {"mode": "paper", "currency": "USD", "cash": 50000, "equity": 120000, "buying_power": 50000},
                    "positions": {"AAPL": {"quantity": 100, "avg_cost": 150, "currency": "USD"},
                                  "MSFT": {"quantity": -20, "avg_cost": 400, "currency": "USD"},
                                  "ZZZNOPRICE": {"quantity": 7, "avg_cost": 12, "currency": "USD"}},
                    "open_orders": [], "fills": []},
         "limits": {"max_position": 0.10, "max_sector": 0.30, "max_currency_non_base": 0.5, "max_drawdown": 0.15},
         "generated": "2026-01-02T21:00:00Z", "journal_ok": True, "kill_switch": False,
         "health": {"last_broker_sync": "2026-07-01T16:00:00Z", "last_proposal_run": "2026-01-02T21:00:00Z"},
         "proposals": [
             {"id": "P1", "key": "P1", "status": "proposed", "action": "INCREASE", "symbol": "AAPL", "side": "BUY", "quantity": 10, "limit_price": 200, "reference_price": 199,
              "weight_now": 0.1, "weight_target": 0.12, "expires": "2099-01-02T23:00:00Z", "rationale": "ok", "risks": [], "risk_checks": ["passed"], "eligible_for_approval": True},
             {"id": "PBAD", "key": "PBAD", "status": "proposed", "action": "INITIATE", "symbol": "NVDA", "side": "BUY", "quantity": 900, "limit_price": 400, "reference_price": 400,
              "weight_now": 0, "weight_target": 0.3, "expires": "2099-01-01T00:00:00Z", "rationale": "x", "risks": [], "risk_checks": ["position 30.0% > max 10%"], "eligible_for_approval": False},
             {"id": "POLD", "key": "POLD", "status": "proposed", "action": "INITIATE", "symbol": "KO", "side": "BUY", "quantity": 1, "limit_price": 60, "reference_price": 60,
              "weight_now": 0, "weight_target": 0.001, "expires": "2020-01-01T00:00:00Z", "rationale": "x", "risks": [], "risk_checks": ["passed"], "eligible_for_approval": True}]}


def _mock(page, writes=None):
    page.route("**/api/desk/state", lambda r: r.fulfill(status=200, content_type="application/json",
                                                         body=json.dumps({"state": STATE, "received_at": "2026-12-17T21:35:00Z", "decisions": []})))
    if writes is not None:
        page.on("request", lambda q: writes.append(q.url) if q.method != "GET" and "/portfolios/-1" in q.url else None)


def test_command_centre_actionable_vs_blocked_and_eastern_time(server, browser):
    page, errs = _page(browser)
    _mock(page)
    page.goto(server + "/#/desk")
    page.wait_for_selector("#desk-proposals article", timeout=20000)
    host = page.inner_text("#desk-proposals")
    assert page.locator("#desk-proposals article").count() == 1 and "AAPL" in host     # only the eligible, live proposal
    assert page.locator("#desk-blocked [data-decision]").count() == 0
    page.click("#desk-blocked summary")
    blk = page.inner_text("#desk-blocked")
    assert "2 blocked candidates" in blk and "NVDA" in blk and "position 30.0% > max 10%" in blk and "KO" in blk and "expired 2019-12-31 19:00 EST" in blk
    assert page.locator("article [data-decision=approve]").count() == 1
    v = page.inner_text("#view")
    assert "2026-12-17 16:35 EST" in v and "2026-07-01 12:00 EDT" in v and "expires 2099-01-02 18:00 EST" in v


def test_ibkr_read_only_portfolio_and_protection(server, browser):
    page, errs = _page(browser)
    writes = []
    _mock(page, writes)
    page.goto(server + "/#/portfolio?p=-1&s=holdings")
    page.wait_for_selector("text=read-only cached snapshot", timeout=30000)
    page.wait_for_selector("#hh tbody tr", timeout=20000)
    t = page.inner_text("#view")
    assert "stale" in t and "2026-01-02 16:00 EST" in t
    assert all(s in page.inner_text("#hh") for s in ("AAPL", "MSFT", "ZZZNOPRICE")) and "unavailable" in page.inner_text("#hh")
    assert page.locator("#pfset").count() == 0
    page.click("nav.subnav.inner a:text-is('Risk')")
    page.wait_for_selector("#prot table, #prot p:not(:has-text('Calculating'))", timeout=30000)
    assert "hypothetical" in page.inner_text("#view")
    assert not writes


def test_search_security_page_without_ranking_panels_and_country_links(server, browser):
    page, errs = _page(browser)
    page.goto(server + "/#/overview")
    page.wait_for_selector("#gq")
    page.fill("#gq", "singapore")
    page.wait_for_selector("#gres a", timeout=20000)
    page.click("#gres a:has-text('Singapore')")
    page.wait_for_selector("#country-links", timeout=20000)
    assert "in the universe" in page.inner_text("#country-links")
    page.goto(server + "/#/universe")
    page.wait_for_selector("#utbl tbody tr", timeout=30000)
    h = page.get_attribute("#utbl tbody tr:first-child", "data-h")
    assert h.startswith("#/security/")
    page.goto(server + "/" + h)
    page.wait_for_selector("text=Identity", timeout=30000)
    t = page.inner_text("#view")
    assert "Coverage" in t and "Portfolio exposure" in t and "Ranking" not in t and "Forecast (shadow)" not in t
    assert not re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}|\bUTC\b", t), "raw UTC timestamp on the security page"


def test_no_raw_utc_or_iso_timestamps(server, browser):
    page, errs = _page(browser)
    _mock(page)
    iso = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}|\bUTC\b")
    for route in ("home", "overview", "markets", "performance", "journal", "validation", "freshness", "calendar", "news", "desk", "autopilot", "paper"):
        page.goto(server + "/#/" + route)
        page.wait_for_function("r => document.body.dataset.route === r", arg=route, timeout=30000)
        page.wait_for_timeout(400)
        t = page.inner_text("#view") + " " + page.inner_text("#asof")
        bad = [m.group(0) for m in iso.finditer(t)]
        assert not bad, (route, bad[:5])
