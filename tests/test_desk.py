"""Approval desk against the broker interface (SimBroker stands in for IBKR paper; same contract): proposals from the
actual account, human approval required, submission re-validation, duplicate prevention, kill switch, fills and
reconciliation, NO ACTION when nothing should change; intelligence events and materiality."""
import json
import shutil
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

from compass import intel_pipeline as IP
from compass.trading.broker import Order, SimBroker
from compass.trading.desk import Desk, load_local_desk_environment
from compass.trading.risk import RiskLimits


def test_local_desk_environment_loads_private_vars_and_checks_identity(tmp_path):
    vars_file = tmp_path / ".dev.vars"
    vars_file.write_text(
        "CF_ACCESS_CLIENT_ID=service-id\n"
        "CF_ACCESS_CLIENT_SECRET=service-secret\n"
        "DESK_TOKEN=desk-token\n"
        "DESK_SERVICE_CLIENT_ID=service-id\n"
        "MC_SITE_URL=https://macro-compass.pages.dev\n"
        "UNRELATED=value\n",
        encoding="utf-8",
    )
    env = {}
    load_local_desk_environment(vars_file, env)
    assert env["CF_ACCESS_CLIENT_ID"] == env["DESK_SERVICE_CLIENT_ID"] == "service-id"
    assert env["CF_ACCESS_CLIENT_SECRET"] == "service-secret"
    assert env["DESK_TOKEN"] == "desk-token"
    assert env["MC_SITE_URL"] == "https://macro-compass.pages.dev"
    assert "UNRELATED" not in env

    with pytest.raises(RuntimeError, match="does not match"):
        load_local_desk_environment(vars_file, {"DESK_SERVICE_CLIENT_ID": "other-id"})


def make_docs(tmp_path):
    """Use the checked-in production Macro Compass output as an immutable fixture."""
    source = Path(__file__).parents[1] / "docs"
    dest = tmp_path / "docs"
    dest.mkdir(parents=True)
    shutil.copy2(source / "data.json", dest / "data.json")
    if (source / "research/global/universe.json").exists():
        (dest / "research/global").mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / "research/global/universe.json", dest / "research/global/universe.json")
    if (source / "universe/security_master.json").exists():
        (dest / "universe").mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / "universe/security_master.json", dest / "universe/security_master.json")
    for sub in ("companies", "market/prices"):
        if (source / sub).exists():
            shutil.copytree(source / sub, dest / sub, dirs_exist_ok=True)
    generated = json.loads((dest / "data.json").read_text())["meta"]["price_asof"]
    return dest, generated


@pytest.fixture
def desk(tmp_path, monkeypatch):
    docs, ds = make_docs(tmp_path)
    from compass import selection as SEL
    R = SEL.rank(docs)
    b = SimBroker(cash=1_000_000)
    # A deterministic clock one hour after the production data build, quotes five minutes old: the data- and
    # quote-freshness checks then pass for the right reason, on any day the suite runs.
    now = datetime.fromisoformat(str(R["generated"]).replace("Z", "+00:00"))
    now = (now if now.tzinfo else now.replace(tzinfo=timezone.utc)) + timedelta(hours=1)
    quote_at = (now - timedelta(minutes=5)).isoformat()
    for r in R["rows"]:
        if r.get("price"):
            b.set_price(r["ticker"], r["price"], quote_at)
    # Safety-flow tests deliberately use a permissive return hurdle; production
    # desks retain the 4% expected-return-after-costs default.
    return Desk(b, docs, tmp_path / "desk", RiskLimits(min_expected_return_after_costs=-1.0), clock=lambda: now), b, R


def test_propose_needs_approval_then_executes_and_reconciles(desk):
    d, b, R = desk
    out = d.propose(reason="test")
    ps = out["proposals"]
    assert ps and all(p["eligible_for_approval"] is not None for p in ps)
    assert d.submit() == [] and not b.fills()                                  # nothing approved -> nothing sent
    ok = [p for p in ps if p["eligible_for_approval"]][:3]
    for p in ok:
        d.decide(p["id"], True, "looks right")
    d.decide([p for p in ps if p["eligible_for_approval"]][3]["id"], False, "no")
    sent = d.submit()
    assert len([x for x in sent if x.get("order_id")]) == 3 and len(b.fills()) == 3
    assert d.submit() == []                                                     # approved ones already sent: no duplicates
    m = d.monitor()
    assert len(m["reconciled"]) == 3
    st = d.proposals()
    assert sum(1 for p in st.values() if p["status"] == "reconciled") == 3 and sum(1 for p in st.values() if p["status"] == "rejected") == 1
    assert d.j.verify()["ok"]


def test_safeguards_kill_drift_expiry_and_risk(desk):
    d, b, R = desk
    ps = [p for p in d.propose()["proposals"] if p["eligible_for_approval"]]
    d.decide(ps[0]["id"], True)
    d.risk.set_flag("KILL", True)
    assert "kill switch" in d.submit()[0]["refused"] and not b.fills()
    d.risk.set_flag("KILL", False)
    b.set_price(ps[0]["symbol"], ps[0]["reference_price"] * 1.05)
    assert "price moved" in d.submit()[0]["refused"][0]
    d.decide(ps[1]["id"], True)
    later = d.clock() + timedelta(hours=5)
    d.clock = lambda: later
    assert all(not x.get("order_id") for x in d.submit())                      # expired approvals are not sent
    bad = [p for p in d.propose()["proposals"] if not p["eligible_for_approval"]]
    if bad:
        with pytest.raises(ValueError):
            d.decide(bad[0]["id"], True)


def test_no_action_when_portfolio_matches(desk):
    d, b, R = desk
    for p in d.propose()["proposals"]:
        if p["eligible_for_approval"]:
            d.decide(p["id"], True)
    d.submit()
    d.monitor()
    out = d.propose(reason="re-check")
    assert all(abs(p["weight_target"] - p["weight_now"]) >= 0.01 for p in out["proposals"])
    if not out["proposals"]:
        assert out["summary"]["decision"].startswith("NO ACTION")


def test_open_broker_order_blocks_conflicting_proposal(desk):
    d, b, R = desk
    from compass import selection as SEL
    candidate = next(s for s in SEL.construct(R)["target"] if s in {r["ticker"] for r in R["rows"]})
    px = next(r["price"] for r in R["rows"] if r["ticker"] == candidate)
    b.connect()
    b.place(Order(candidate, "BUY", 1, "LMT", px * 0.5))  # resting order, not marketable
    out = d.propose(reason="open order check")
    assert candidate in out["summary"]["symbols_held_by_open_orders"]
    assert candidate not in {p["symbol"] for p in out["proposals"]}


def test_events_dedupe_corroboration_materiality(tmp_path):
    I = IP.Item
    items = [I("a", "Acme raises full-year guidance after record quarter", "u1", "Reuters", "2026-12-14T12:00:00Z", "news", ["C01"]),
             I("b", "Acme lifts guidance on strong demand", "u2", "CNBC", "2026-12-14T13:00:00Z", "news", ["C01"]),
             I("c", "Should you buy Acme now?", "u3", "Motley Fool", "2026-12-14T14:00:00Z", "news", ["C02"]),
             I("d", "Market chatter: Acme in talks to buy Beta", "u4", "MT Newswires", "2026-12-14T15:00:00Z", "news", ["C03"])]
    ev = {e["tickers"][0]: e for e in IP.build_events(items, {"C01": "held", "C02": "held", "C03": "held"})}
    assert ev["C01"]["independent_sources"] == 2 and ev["C01"]["corroborated"] and ev["C01"]["materiality"] in ("high", "critical")
    assert ev["C01"]["action"] == "thesis review"
    assert ev["C02"]["evidence"] == "commentary" and ev["C02"]["materiality"] == "low"
    assert ev["C03"]["evidence"].startswith("speculation") and ev["C03"]["materiality"] in ("moderate", "low")


def test_edgar_atom_parse_and_run_state(tmp_path):
    xml = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry><title>8-K - ACME CORP (0000000003) (Filer)</title>
    <link href="https://www.sec.gov/Archives/x.htm"/><updated>2026-12-14T16:05:00-05:00</updated><id>urn:x:1</id></entry>
    <entry><title>8-K - OTHER (0000999999) (Filer)</title><updated>2026-12-14T16:05:00-05:00</updated><id>urn:x:2</id></entry></feed>"""
    it = IP.parse_edgar_atom(xml, {"3": "C03"})
    assert len(it) == 1 and it[0].tickers == ["C03"] and it[0].form == "8-K" and it[0].published == "2026-12-14T21:05:00Z"
    docs, ds = make_docs(tmp_path)
    sm = json.loads((docs / "universe/security_master.json").read_text())
    sm["securities"].append({"ticker": "C03", "cik": "3", "country_listing": "USA"})
    (docs / "universe/security_master.json").write_text(json.dumps(sm))

    class Rsp:
        status_code, text = 200, xml
    import os
    os.environ.setdefault("SEC_USER_AGENT", "t t@x")
    r1 = IP.run(docs, tmp_path / "st2", held={"C03": 1}, sec_get=lambda u: Rsp(), today=ds[-1])
    assert r1["health"]["sec_items"] >= 1
    r2 = IP.run(docs, tmp_path / "st2", held={"C03": 1}, sec_get=lambda u: Rsp(), today=ds[-1])
    assert r2["health"]["new_items"] == 0 and not r2["thesis_reviews"]            # unchanged information is not re-processed


def test_failed_candidates_are_never_approvable_or_submittable(desk):
    """eligibility is enforced at proposal, at approval and again at submission; an earlier pass is never trusted"""
    d, b, R = desk
    ps = d.propose(reason="test")["proposals"]
    good = [p for p in ps if p["eligible_for_approval"]]
    assert good
    for p in (p for p in ps if not p["eligible_for_approval"]):
        assert p["risk_checks"] and p["risk_checks"] != ["passed"]
        with pytest.raises(ValueError):
            d.decide(p["id"], True)
    p0 = good[0]
    real = d.clock
    d.clock = lambda: real() + timedelta(minutes=45)                     # quotes now 50 min old (limit 30)
    with pytest.raises(ValueError, match="no longer passes"):
        d.decide(p0["id"], True)
    assert any(r["data"]["id"] == p0["id"] for r in d.j.records("approve_refused"))
    assert d.proposals()[p0["id"]]["status"] == "proposed"
    d.clock = real
    d.decide(p0["id"], True)                                              # valid now: approved
    d.risk.L.max_position = 1e-6                                          # a limit breached after approval
    out = d.submit()
    assert any(x.get("id") == p0["id"] and any("position" in w for w in x["refused"]) for x in out)
    assert not b.fills()


def test_data_freshness_blocks_proposals(desk):
    d, b, R = desk
    real = d.clock
    d.clock = lambda: real() + timedelta(days=5)                          # data.json build 5 days old (limit 3)
    ps = d.propose(reason="test")["proposals"]
    assert ps and not any(p["eligible_for_approval"] for p in ps)
    assert all(any("intelligence snapshot stale" in c for c in p["risk_checks"]) for p in ps)
