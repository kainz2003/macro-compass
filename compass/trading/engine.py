"""One paper-trading cycle: halts -> reconcile -> snapshot -> decide -> risk-check -> execute -> record.

The engine never trades when a halt applies (kill switch, pause, broker disconnected, daily-loss or drawdown limit,
stale intelligence). Orders carry an idempotency key (date:symbol:side) so a re-run on the same day cannot send a
duplicate. At most `max_trades_per_day` orders are sent per trading day (a ceiling, not a target).
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

from .broker import Broker, LiveAccountRefused, Order, SimBroker
from .decision import DecisionEngine, as_dict, load_snapshot, price_stats
from .journal import Journal
from .risk import RiskManager


def _age_days(ts: str | None, now: datetime) -> float | None:
    if not ts:
        return None
    try:
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        return (now - t).total_seconds() / 86400
    except ValueError:
        return None


class Engine:
    def __init__(self, broker: Broker, docs: Path, state_dir: Path, risk: RiskManager | None = None, decider: DecisionEngine | None = None, clock=None, desk=None):
        if broker.mode not in ("paper", "simulated"):
            raise LiveAccountRefused(f"broker mode {broker.mode!r}: only paper or simulated brokers are accepted")
        # orders go directly only to the simulator; for IBKR paper the engine is a proposal source for the approval desk
        self.simulated, self.desk = isinstance(broker, SimBroker), desk
        self.b, self.docs, self.dir = broker, Path(docs), Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.risk = risk or RiskManager(state_dir=self.dir)
        self.risk.dir = self.dir
        self.dec = decider or DecisionEngine(max_position=self.risk.L.max_position, hurdle=self.risk.L.min_expected_return_after_costs)
        self.j = Journal(self.dir / "journal.jsonl")
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.state_path = self.dir / "state.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"peak_equity": None, "day": None, "day_start_equity": None, "keys": {}, "equity_curve": []}

    def _save(self):
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    def cycle(self) -> dict:
        now = self.clock()
        day, ts = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%dT%H:%M:%SZ")
        if not self.b.connected():
            try:
                self.b.connect()
            except LiveAccountRefused:
                raise
            except Exception as e:  # noqa: BLE001 - disconnection is a halt, not a crash
                self.j.append("halt", {"reasons": [f"broker connection failed: {str(e)[:160]}"]}, ts)
                return {"status": "halted", "reasons": ["broker disconnected"]}
        acct = self.b.account()
        eq = acct["equity"]
        if self.state["day"] != day:
            self.state.update(day=day, day_start_equity=eq, keys={})
        self.state["peak_equity"] = max(self.state["peak_equity"] or eq, eq)
        if not self.state["equity_curve"] or self.state["equity_curve"][-1][0] != day:
            self.state["equity_curve"].append([day, eq])
        else:
            self.state["equity_curve"][-1][1] = eq
        snap = load_snapshot(self.docs)
        self.j.append("snapshot", {"hash": snap["hash"], "generated": snap["generated"], "companies": len(snap["companies"]), "account": {k: acct[k] for k in ("mode", "equity", "cash")}}, ts)
        pos = self.b.positions()
        self.j.append("reconcile", {"positions": {s: p.quantity for s, p in pos.items()}, "open_orders": len(self.b.open_orders())}, ts)
        halts = self.risk.halt_reasons(eq, self.state["day_start_equity"], self.state["peak_equity"], _age_days(snap["generated"], now), self.b.connected())
        if self.risk.kill_switch():
            n = self.b.cancel_all()
            self.j.append("control", {"action": "kill switch: cancel all open orders", "cancelled": n}, ts)
        if halts:
            self.j.append("halt", {"reasons": halts}, ts)
            self._save()
            return {"status": "halted", "reasons": halts, "equity": eq}
        syms = set(snap["companies"]) | set(pos)
        stats = {s: price_stats(self.docs, s) for s in syms}
        prices = {}
        for s in syms:
            q = self.b.price(s)
            if q is None and stats.get(s):
                q = (stats[s]["last"], stats[s]["as_of"] + "T21:00:00Z")
            prices[s] = q
            if q and hasattr(self.b, "set_price"):          # simulator: fills at the same (labelled) price the risk check saw
                self.b.set_price(s, q[0], q[1])
        mv = {s: p.quantity * (prices.get(s) or (p.avg_cost,))[0] for s, p in pos.items()}
        decisions = self.dec.decide(snap, stats, mv, eq)
        trades = sum(1 for k in self.state["keys"])
        sent, rejected, routed = [], [], []
        for d in decisions:
            rec = as_dict(d) | {"snapshot": snap["hash"], "ts": ts}
            self.j.append("decision", rec, ts)
            if d.action not in ("BUY", "SELL", "REDUCE"):
                continue
            px = prices.get(d.symbol)
            if not px:
                self.j.append("risk_rejection", {"symbol": d.symbol, "reasons": ["no price"]}, ts)
                continue
            cur_q = pos[d.symbol].quantity if d.symbol in pos else 0.0
            tgt_q = math.floor(d.target_weight * eq / px[0]) if d.action != "SELL" else 0
            qty = tgt_q - cur_q
            if abs(qty) < 1:
                continue
            side = "BUY" if qty > 0 else "SELL"
            o = Order(d.symbol, side, float(abs(qty)), key=f"{day}:{d.symbol}:{side}", reason=d.reason)
            age = (now - datetime.fromisoformat(px[1].replace("Z", "+00:00"))).total_seconds() / 60 if px[1] else None
            st = stats.get(d.symbol) or {}
            reasons = self.risk.check(o, {"equity": eq, "positions": mv, "sector_of": snap["sector_of"], "currency_of": {}, "base": "USD", "price": px[0],
                                          "quote_age_min": age, "adv_value": st.get("adv_value"), "trades_today": trades, "keys_today": set(self.state["keys"]),
                                          "expected_return": d.expected_return, "est_cost_pct": 0.0})
            if reasons:
                rejected.append({"symbol": d.symbol, "side": side, "reasons": reasons})
                self.j.append("risk_rejection", {"symbol": d.symbol, "side": side, "quantity": o.quantity, "reasons": reasons}, ts)
                continue
            if not self.simulated:                            # one controlled path: real (paper) brokers only via the approval desk
                routed.append({"symbol": d.symbol, "target_weight": 0.0 if d.action == "SELL" else d.target_weight, "action": d.action, "reason": d.reason,
                               "expected_return": d.expected_return, "price": px[0], "adv_value": st.get("adv_value"), "data_date": snap["generated"], "decision": {k: v for k, v in rec.items() if k in ("action", "reason", "score", "snapshot")}})
                self.j.append("proposal_routed", {"symbol": d.symbol, "side": side, "quantity": o.quantity, "to": "approval desk"}, ts)
                continue
            o = self.b.place(o)
            self.state["keys"][o.key] = o.id
            trades += 1
            mv[d.symbol] = mv.get(d.symbol, 0.0) + (o.quantity if side == "BUY" else -o.quantity) * px[0] if o.status in ("filled", "submitted") else mv.get(d.symbol, 0.0)
            sent.append({"symbol": o.symbol, "side": side, "quantity": o.quantity, "status": o.status, "id": o.id})
            self.j.append("order", {"symbol": o.symbol, "side": side, "quantity": o.quantity, "status": o.status, "id": o.id, "key": o.key, "reason": o.reason}, ts)
        known = {r["data"].get("order_id") for r in self.j.records("fill")}
        for f in self.b.fills():
            if f.order_id not in known:
                self.j.append("fill", {"order_id": f.order_id, "symbol": f.symbol, "side": f.side, "quantity": f.quantity, "price": f.price, "commission": f.commission, "time": f.time}, ts)
        self._save()
        out = {"status": "ok", "equity": eq, "decisions": len(decisions), "orders": sent, "rejected": rejected, "snapshot": snap["hash"][:12]}
        if not self.simulated:
            out["routed_to_desk"] = routed
            if routed and self.desk is not None:
                out["desk"] = self.desk.propose_from("rules engine", routed, "rules-engine cycle")["summary"]
        return out
