from datetime import datetime, timedelta, timezone

from compass.trading.learning import DecisionLearning


def test_shadow_learning_tracks_thesis_rejection_return_and_never_changes_production(tmp_path):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    l = DecisionLearning(tmp_path / "learning.jsonl", horizon_days=21)
    p = {"id": "P1", "symbol": "ABC", "side": "BUY", "created": now.isoformat(), "reference_price": 100,
         "expected_return": 0.1, "rationale": "existing production score", "trigger": "weekly",
         "model": {"version": "fixture"}, "evidence": {"score": 75, "rank": 2, "thesis": {"stance": "attractive", "invalidation": ["margin < 5%"]}}}
    l.thesis(p, {"us_phase": "Expansion"})
    l.thesis_review({"id": "P1", "changed": ["valuation fell"]})
    l.decision("P1", "reject", "cash reserved for taxes")
    l.mark("P1", "ABC", 100, now)
    l.mark("P1", "ABC", 100, now + timedelta(hours=1))  # once per UTC date
    l.mark("P1", "ABC", 112, now + timedelta(days=22))
    report = l.report({"P1": p}, now + timedelta(days=22))
    assert report["evaluated"] == 1
    assert report["missed_opportunities"] == 1
    assert report["recommendation_directional_accuracy"] == 1
    assert report["macro_regime_attribution"]["Expansion"]["n"] == 1
    assert report["subsequent_thesis_reviews"] == 1
    assert l._records()[0]["data"]["original_thesis"]["invalidation"] == ["margin < 5%"]
    assert report["shadow_only"] is True and report["production_feedback_enabled"] is False
    assert report["risk_adjusted_return_sharpe"] is None  # no broker NAV history
    assert sum(1 for r in l._records() if r["kind"] == "mark") == 2


def test_learning_uses_filled_price_and_commission_for_realized_trade(tmp_path):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    l = DecisionLearning(tmp_path / "learning.jsonl", horizon_days=1)
    p = {"id": "P2", "symbol": "XYZ", "side": "BUY", "created": now.isoformat(), "reference_price": 100,
         "expected_return": 0.05, "evidence": {"score": 70, "rank": 3}}
    l.thesis(p)
    l.decision("P2", "approve", "approved after review")
    l.append("fill", {"id": "P2", "quantity": 2, "price": 105, "commission": 1})
    l.mark("P2", "XYZ", 100, now + timedelta(days=2))
    o = l.outcome(p, now + timedelta(days=2))
    assert round(o["trade_return_before_costs"], 6) == round(100 / 105 - 1, 6)
    assert o["realized_return"] < o["trade_return_before_costs"]
    assert o["class"] == "false_positive"
