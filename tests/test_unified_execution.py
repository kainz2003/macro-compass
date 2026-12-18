"""One controlled order path: every IBKR order needs a desk approval record; the rules engine is a proposal source."""
import pytest

from compass.trading.broker import ApprovalRequired, Order, SimBroker
from compass.trading.desk import Desk
from compass.trading.engine import Engine
from compass.trading.ibkr import IBKRBroker
from compass.trading.risk import RiskLimits, RiskManager
from tests.test_trading import NOW, FakeIB, _docs


class PaperProxy:
    """an IBKR-like paper broker (not the simulator): same approval rule as IBKRBroker.place; records every call"""
    name, mode = "ibkr-test", "paper"

    def __init__(self, cash=100_000):
        self.s, self.placed = SimBroker(cash=cash), []

    def __getattr__(self, k):
        return getattr(self.s, k)

    def account(self):
        return self.s.account() | {"mode": "paper", "buying_power": self.s.cash}

    def place(self, order, approval=None):
        if not (approval and approval.get("kind") == "approve" and approval.get("id") == order.key and len(approval.get("hash", "")) == 64):
            raise ApprovalRequired(order.key)
        self.placed.append((order.symbol, order.side, approval["id"]))
        return self.s.place(order)


def test_ibkr_adapter_refuses_orders_without_a_desk_approval():
    b = IBKRBroker(port=4002, ib=FakeIB(["DU1"]), module=object())
    o = Order("AAA", "BUY", 1.0, "LMT", 10.0, key="P123")
    for bad in (None, {}, {"kind": "approve", "id": "OTHER", "hash": "0" * 64}, {"kind": "reject", "id": "P123", "hash": "0" * 64}, {"kind": "approve", "id": "P123", "hash": "x"}):
        with pytest.raises(ApprovalRequired):
            b.place(o, approval=bad)


def _setup(tmp_path, limits=None):
    docs = _docs(tmp_path, NOW.isoformat())
    b = PaperProxy()
    for s in ("AAA", "BBB", "CCC"):
        b.s.set_price(s, 100.0, NOW.isoformat().replace("+00:00", "Z"))
    b.connect()
    desk = Desk(b, docs, tmp_path / "desk", limits=limits, clock=lambda: NOW)
    eng = Engine(b, docs, tmp_path / "paper", RiskManager(RiskLimits(max_quote_age_minutes=4320)), clock=lambda: NOW, desk=desk)
    return b, desk, eng


def test_rules_engine_on_a_paper_broker_only_proposes(tmp_path):
    b, desk, eng = _setup(tmp_path)
    r = eng.cycle()
    assert r["orders"] == [] and b.placed == []                              # no direct order
    assert r["routed_to_desk"] and r["desk"]["origin"] == "rules engine"
    props = [p for p in desk.proposals().values() if p["origin"] == "rules engine"]
    assert props and all(p["status"] == "proposed" for p in props)
    assert {x["kind"] for x in eng.j.records()} >= {"decision", "proposal_routed"} and "order" not in {x["kind"] for x in eng.j.records()}
    assert desk.submit() == [] and b.placed == []                             # nothing approved: nothing sent
    p = next(p for p in props if p["eligible_for_approval"])
    desk.decide(p["id"], True)
    out = desk.submit()
    assert b.placed == [(p["symbol"], p["side"], p["id"])] and out and out[0].get("id") == p["id"]
    assert desk.submit() == [] or all("refused" in x or x.get("id") != p["id"] for x in desk.submit())   # never twice
    assert len(b.placed) == 1


def test_every_origin_gets_the_same_risk_checks_and_kill_switch(tmp_path):
    b, desk, eng = _setup(tmp_path, limits=RiskLimits(max_position=0.05, max_quote_age_minutes=4320, min_expected_return_after_costs=-1.0))
    desk.propose_from("rules engine", [{"symbol": "AAA", "target_weight": 0.20, "reason": "test", "expected_return": 0.2, "adv_value": 1e9, "data_date": NOW.date().isoformat()}], "test")
    p = next(p for p in desk.proposals().values() if p["origin"] == "rules engine")
    assert not p["eligible_for_approval"] and any("position" in c for c in p["risk_checks"])
    with pytest.raises(ValueError):
        desk.decide(p["id"], True)                                            # a failed risk check cannot be approved
    desk.propose_from("rules engine", [{"symbol": "BBB", "target_weight": 0.04, "reason": "test", "expected_return": 0.2, "adv_value": 1e9, "data_date": NOW.date().isoformat()}], "test")
    q = next(p for p in desk.proposals().values() if p["symbol"] == "BBB")
    desk.decide(q["id"], True)
    desk.risk.set_flag("KILL", True, "test")
    assert "kill switch" in str(desk.submit()) and b.placed == []
    with pytest.raises(ValueError):
        desk.propose_from("selection", [], "x")                               # the desk's own origin cannot be spoofed


def test_sources_do_not_supersede_each_other(tmp_path):
    b, desk, eng = _setup(tmp_path)
    desk.propose_from("rules engine", [{"symbol": "AAA", "target_weight": 0.04, "reason": "t", "adv_value": 1e9, "data_date": NOW.date().isoformat()}], "t")
    pid = next(p["id"] for p in desk.proposals().values() if p["origin"] == "rules engine")
    desk.propose_from("strategic allocation", [{"symbol": "BBB", "target_weight": 0.04, "reason": "t", "adv_value": 1e9, "data_date": NOW.date().isoformat()}], "t")
    assert desk.proposals()[pid]["status"] == "proposed"
    desk.propose_from("rules engine", [{"symbol": "CCC", "target_weight": 0.04, "reason": "t", "adv_value": 1e9, "data_date": NOW.date().isoformat()}], "t")
    assert desk.proposals()[pid]["status"] == "expired"


def test_simulator_keeps_direct_simulated_execution(tmp_path):
    docs = _docs(tmp_path, NOW.isoformat())
    eng = Engine(SimBroker(cash=100_000), docs, tmp_path / "p", RiskManager(RiskLimits(max_quote_age_minutes=4320)), clock=lambda: NOW)
    assert eng.cycle()["orders"]                                              # simulation capability preserved
