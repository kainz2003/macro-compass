"""Auditable, shadow-only evaluation of desk recommendations.

The ledger records original theses, owner decisions, daily marks and eventual outcomes.
It reports diagnostics but never changes production scores, targets, limits or orders.
Any future learning changes require a separate validated model release.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path


class DecisionLearning:
    VERSION = "shadow-learning-1"

    def __init__(self, path: Path, horizon_days: int = 21):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.horizon_days = int(horizon_days)

    def _records(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out

    def append(self, kind: str, data: dict, at: datetime | None = None) -> None:
        row = {"at": (at or datetime.now(timezone.utc)).isoformat(), "kind": kind, "data": data}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True, default=str) + "\n")

    def thesis(self, proposal: dict, regime: dict | None = None) -> None:
        self.append("thesis", {"id": proposal["id"], "symbol": proposal["symbol"], "side": proposal["side"],
                               "created": proposal["created"], "reference_price": proposal["reference_price"],
                               "expected_return": proposal.get("expected_return"), "score": (proposal.get("evidence") or {}).get("score"),
                               "rank": (proposal.get("evidence") or {}).get("rank"), "rationale": proposal.get("rationale"),
                               "original_thesis": (proposal.get("evidence") or {}).get("thesis"),
                               "valuation": {k: (proposal.get("evidence") or {}).get(k) for k in ("value_per_share", "bear", "bull", "valuation_date", "expected_returns", "confidence")},
                               "score_components": (proposal.get("evidence") or {}).get("components"),
                               "sector": (proposal.get("evidence") or {}).get("sector"),
                               "risks": proposal.get("risks"), "trigger": proposal.get("trigger"),
                               "regime": regime, "status": "open", "model": proposal.get("model")})

    def decision(self, proposal_id: str, decision: str, note: str = "", by: str = "owner") -> None:
        self.append("owner_decision", {"id": proposal_id, "decision": decision, "note": note, "by": by})

    def thesis_review(self, review: dict) -> None:
        """Persist subsequent Macro Compass refreshes against the original thesis."""
        self.append("thesis_review", review)

    def mark(self, proposal_id: str, symbol: str, price: float, at: datetime) -> None:
        if price is None or not math.isfinite(float(price)) or price <= 0:
            return
        date = at.astimezone(timezone.utc).date().isoformat()
        records = self._records()
        if any(r["kind"] == "mark" and r["data"].get("id") == proposal_id and r["data"].get("date") == date for r in records):
            return
        self.append("mark", {"id": proposal_id, "symbol": symbol, "price": float(price), "date": date}, at)

    def account_mark(self, equity: float, at: datetime) -> None:
        if equity is None or not math.isfinite(float(equity)) or equity <= 0:
            return
        date = at.astimezone(timezone.utc).date().isoformat()
        if any(r["kind"] == "account_mark" and r["data"].get("date") == date for r in self._records()):
            return
        self.append("account_mark", {"date": date, "equity": float(equity)}, at)

    def outcome(self, proposal: dict, at: datetime) -> dict | None:
        rows = self._records()
        thesis = next((r["data"] for r in rows if r["kind"] == "thesis" and r["data"].get("id") == proposal["id"]), None)
        if not thesis:
            return None
        start = thesis.get("reference_price")
        decision = next((r["data"] for r in rows if r["kind"] == "owner_decision" and r["data"].get("id") == proposal["id"]), {})
        fills = [r["data"] for r in rows if r["kind"] == "fill" and r["data"].get("id") == proposal["id"]]
        marks = [r["data"] for r in rows if r["kind"] == "mark" and r["data"].get("id") == proposal["id"]]
        if not marks or (at.date() - datetime.fromisoformat(thesis["created"].replace("Z", "+00:00")).date()).days < self.horizon_days:
            return None
        end = max(marks, key=lambda x: x["date"])
        ret = end["price"] / start - 1 if start else None
        signed = ret if thesis["side"] == "BUY" else -ret
        fee = sum(float(f.get("commission", 0) or 0) for f in fills)
        qty = sum(float(f.get("quantity", 0) or 0) for f in fills)
        notional = sum(float(f.get("quantity", 0) or 0) * float(f.get("price", 0) or 0) for f in fills)
        avg_fill = notional / qty if qty else None
        trade_return = (end["price"] / avg_fill - 1) * (1 if thesis["side"] == "BUY" else -1) if avg_fill else None
        realized = trade_return - (fee / notional if notional else 0) if trade_return is not None else None
        cls = "false_positive" if decision.get("decision") == "approve" and realized is not None and realized < 0 else \
              "missed_opportunity" if decision.get("decision") == "reject" and signed > 0 else \
              "successful_trade" if fills and realized > 0 else "other"
        return {"id": proposal["id"], "symbol": proposal["symbol"], "decision": decision.get("decision", "unreviewed"),
                "expected_return": thesis.get("expected_return"), "realized_return": realized if fills else None,
                "trade_return_before_costs": trade_return,
                "opportunity_return": signed, "class": cls, "rank": thesis.get("rank"), "score": thesis.get("score"),
                "regime": thesis.get("regime"), "commission": fee, "horizon_days": self.horizon_days,
                "evaluated_at": at.isoformat(), "shadow_only": True}

    def report(self, proposals: dict | None = None, at: datetime | None = None) -> dict:
        now = at or datetime.now(timezone.utc)
        records = self._records()
        pmap = proposals or {}
        outcomes = [self.outcome(p, now) for p in pmap.values()]
        outcomes = [o for o in outcomes if o]
        recorded = {r["data"].get("id") for r in records if r["kind"] == "outcome"}
        for o in outcomes:
            if o["id"] not in recorded:
                self.append("outcome", o, now)
                recorded.add(o["id"])
        records = self._records()
        classes = {k: sum(o["class"] == k for o in outcomes) for k in ("false_positive", "missed_opportunity", "successful_trade", "other")}
        actual = [o["realized_return"] for o in outcomes if o["realized_return"] is not None]
        sharpe = None
        marks: dict[str, list[float]] = {}
        for r in records:
            if r["kind"] == "mark":
                marks.setdefault(r["data"]["id"], []).append(r["data"]["price"])
        nav = [r["data"]["equity"] for r in records if r["kind"] == "account_mark"]
        daily = [b / a - 1 for a, b in zip(nav, nav[1:]) if a]
        if len(daily) > 1:
            mu = sum(daily) / len(daily)
            sd = (sum((x - mu) ** 2 for x in daily) / (len(daily) - 1)) ** 0.5
            sharpe = mu / sd * (252 ** 0.5) if sd else None
        pairs = [(o.get("score"), o.get("opportunity_return")) for o in outcomes
                 if o.get("score") is not None and o.get("opportunity_return") is not None]
        rank_corr = None
        if len(pairs) >= 3:
            def ranks(values):
                order = sorted(range(len(values)), key=lambda i: values[i])
                result = [0.0] * len(values)
                for j, i in enumerate(order):
                    result[i] = float(j)
                return result
            xs, ys = ranks([x for x, _ in pairs]), ranks([y for _, y in pairs])
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            vx, vy = sum((x - mx) ** 2 for x in xs), sum((y - my) ** 2 for y in ys)
            rank_corr = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (vx * vy) ** 0.5 if vx and vy else None
        by_regime = {}
        for o in outcomes:
            label = str((o.get("regime") or {}).get("us_phase") or "unknown")
            by_regime.setdefault(label, []).append(o["opportunity_return"])
        regime_stats = {k: {"n": len(v), "mean_opportunity_return": sum(v) / len(v)} for k, v in by_regime.items()}
        perf_pairs = [(o.get("expected_return"), o.get("realized_return") if o.get("realized_return") is not None else o.get("opportunity_return")) for o in outcomes]
        perf_pairs = [(a, b) for a, b in perf_pairs if a is not None and b is not None]
        reviews = [r["data"] for r in records if r["kind"] == "thesis_review"]
        return {"version": self.VERSION, "shadow_only": True, "production_feedback_enabled": False,
                "records": len(records), "theses": sum(r["kind"] == "thesis" for r in records),
                "owner_decisions": sum(r["kind"] == "owner_decision" for r in records), "subsequent_thesis_reviews": len(reviews),
                "evaluated": len(outcomes),
                "false_positives": classes["false_positive"], "missed_opportunities": classes["missed_opportunity"],
                "successful_trades": classes["successful_trade"], "mean_realized_return": sum(actual) / len(actual) if actual else None,
                "risk_adjusted_return_sharpe": sharpe, "ranking_return_spearman": rank_corr,
                "recommendation_directional_accuracy": sum((a >= 0) == (b >= 0) for a, b in perf_pairs) / len(perf_pairs) if perf_pairs else None,
                "macro_regime_attribution": regime_stats, "outcomes": outcomes[-100:],
                "caveat": "Shadow diagnostics only; sample size and selection bias must be validated before any model change."}
