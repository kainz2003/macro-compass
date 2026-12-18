"""Approval desk: Macro Compass proposes, a human approves, IBKR PAPER executes, the desk reconciles.

  python -m compass.trading.desk sync                    pull the actual IBKR paper account: cash, buying power, positions, orders, fills
  python -m compass.trading.desk propose                 intelligence + research -> proposed trades for the ACTUAL portfolio (or NO ACTION)
  python -m compass.trading.desk approve <id> | reject <id> [--note ...]
  python -m compass.trading.desk submit                  send approved, still-valid proposals to IBKR PAPER
  python -m compass.trading.desk monitor                 order status, fills, reconciliation against expected positions
  python -m compass.trading.desk loop [--every 600]      every 10 minutes: intelligence, sync, approvals from the website, submit,
                                                         monitor, publish; proposals daily (or on a material event); weekly review
  python -m compass.trading.desk status | kill | resume

IBKR is authoritative for balances, positions, orders and fills: the desk never keeps its own position book; it reads
the broker every cycle. Every action is in the hash-chained journal (state dir, never in the repository).
SAFEGUARDS  human approval for every order (a proposal is never sent without an 'approve' record); PAPER only (the
IBKR adapter refuses non-paper ports and accounts not starting with 'DU'; no switch); kill switch (KILL file:
nothing is sent, open orders cancelled); proposals expire (PROPOSAL_TTL) and are re-validated at submission
(price drift vs the proposal, buying power, position / sector / exposure limits, data freshness, daily trade ceiling);
one order per proposal (idempotency key = proposal id, also checked against the broker's open orders and fills);
failures are recorded and nothing is retried blindly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .broker import Broker, Order
from .journal import Journal
from .learning import DecisionLearning
from .risk import RiskLimits, RiskManager


_LOCAL_DESK_VARS = (
    "CF_ACCESS_CLIENT_ID",
    "CF_ACCESS_CLIENT_SECRET",
    "DESK_TOKEN",
    "DESK_SERVICE_CLIENT_ID",
    "MC_SITE_URL",
)


def load_local_desk_environment(path: Path | None = None, environ=None) -> None:
    """Load desk credentials from the ignored Pages .dev.vars file without logging them.

    Explicit process environment values take precedence. The service-token client ID is
    shared by the local agent and Pages; fail closed if both configured IDs disagree.
    """
    env = os.environ if environ is None else environ
    vars_path = path or Path(__file__).resolve().parents[2] / ".dev.vars"
    values = {}
    try:
        lines = vars_path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key, value = key.strip(), value.strip()
        if key in _LOCAL_DESK_VARS:
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if value:
                values[key] = value
    for key in _LOCAL_DESK_VARS:
        if key not in env and key in values:
            env[key] = values[key]
    client_id = env.get("CF_ACCESS_CLIENT_ID")
    service_id = env.get("DESK_SERVICE_CLIENT_ID")
    if client_id and not service_id:
        env["DESK_SERVICE_CLIENT_ID"] = client_id
    elif client_id and service_id and client_id != service_id:
        raise RuntimeError("Desk service-token client ID configuration does not match")

PROPOSAL_TTL_MIN = 120
MAX_DRIFT = 0.02                       # price move since the proposal that voids it
MIN_TRADE_W = 0.01                     # weight changes smaller than this are not worth trading
VERSION = "desk-1.0.0"


def utc(dt: datetime | None = None) -> str:
    return (dt or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def quote_age_minutes(asof: str | None, now: datetime) -> float | None:
    if not asof:
        return None
    try:
        t = datetime.fromisoformat(asof.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return max(0.0, (now.astimezone(timezone.utc) - t.astimezone(timezone.utc)).total_seconds() / 60)
    except (ValueError, TypeError):
        return None


class Desk:
    def __init__(self, broker: Broker, docs: Path, state: Path, limits: RiskLimits | None = None, clock=None):
        self.b, self.docs, self.dir = broker, Path(docs), Path(state)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.j = Journal(self.dir / "desk_journal.jsonl")
        self.learning = DecisionLearning(self.dir / "learning.jsonl")
        self.risk = RiskManager(limits or RiskLimits(), self.dir)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # ------------------------------------------------------------------ broker state (authoritative)
    def sync(self) -> dict:
        if not self.b.connected():
            self.b.connect()
        acct = self.b.account()
        if acct.get("mode") not in ("paper", "simulated"):
            raise RuntimeError("desk refuses non-paper accounts")
        pos = {s: {"quantity": p.quantity, "avg_cost": p.avg_cost, "currency": p.currency} for s, p in self.b.positions().items()}
        prices = {}
        for s in pos:
            px = self.b.price(s)
            if px:
                prices[s] = {"price": px[0], "as_of": px[1]}
        eq = acct.get("equity") or 0.0
        for s, p in pos.items():
            v = p["quantity"] * (prices.get(s, {}).get("price") or p["avg_cost"])
            p.update(value=v, weight=v / eq if eq else None, price=prices.get(s, {}).get("price"), price_as_of=prices.get(s, {}).get("as_of"))
        snap = {"at": utc(self.clock()), "account": {k: acct.get(k) for k in ("mode", "cash", "equity", "market_value", "buying_power", "available_funds", "currency")},
                "account_id_masked": (str(acct.get("account", ""))[:2] + "***") if acct.get("account") else None, "positions": pos,
                "open_orders": [o.__dict__ for o in self.b.open_orders()], "fills": [f.__dict__ for f in self.b.fills()][-200:], "source": f"{self.b.name} ({acct.get('mode')})"}
        self.j.append("sync", {"equity": snap["account"]["equity"], "cash": snap["account"]["cash"], "positions": len(pos)})
        snap["portfolio_analysis"] = self._portfolio_analysis(snap)
        self.learning.account_mark(float(snap["account"].get("equity") or 0), self.clock())
        (self.dir / "broker_snapshot.json").write_text(json.dumps(snap, indent=1, default=str))
        return snap

    def _portfolio_analysis(self, snap: dict) -> dict:
        """Actual broker holdings, grouped using the configured 27-instrument strategic universe."""
        from ..autopilot.config import UNIVERSE
        sectors = {}
        try:
            data = json.loads((self.docs / "data.json").read_text(encoding="utf-8"))
            sectors.update({x.get("ticker"): x.get("sector") for x in data.get("stocks", []) if x.get("ticker")})
        except (OSError, ValueError):
            pass
        try:
            master = json.loads((self.docs / "universe/security_master.json").read_text(encoding="utf-8"))
            sectors.update({x.get("ticker"): x.get("sector") for x in master.get("securities", []) if x.get("ticker") and x.get("sector")})
        except (OSError, ValueError):
            pass
        eq = float(snap["account"].get("equity") or 0)
        groups: dict[str, float] = {}
        etfs = {}
        gross = sum(abs(float(p.get("value") or 0)) for p in snap["positions"].values())
        for sym, p in snap["positions"].items():
            meta = UNIVERSE.get(sym)
            sleeve = (meta[0] if meta else "other")
            sector = (meta[3] if meta else None) or p.get("sector") or sectors.get(sym) or "unclassified"
            groups[sector] = groups.get(sector, 0.0) + float(p.get("value") or 0)
            if meta:
                etfs[sym] = {"value": p.get("value"), "weight": p.get("weight"), "sleeve": sleeve,
                             "region": meta[1], "currency_exposure": meta[2]}
        pending_value = 0.0
        for o in snap["open_orders"]:
            price = o.get("limit_price")
            if price:
                value = abs(float(o.get("quantity") or 0) * float(price))
                pending_value += value
                gross += value
                meta = UNIVERSE.get(o.get("symbol"))
                sector = (meta[3] if meta else None) or sectors.get(o.get("symbol")) or "unclassified"
                groups[sector] = groups.get(sector, 0.0) + value
        return {"strategic_instruments_supported": len(UNIVERSE), "held_etfs": etfs,
                "sector_weights": {k: v / eq for k, v in groups.items()} if eq else {},
                "gross_exposure_including_open_orders": gross / eq if eq else None,
                "open_order_notional": pending_value,
                "cash_weight": (snap["account"].get("cash") or 0) / eq if eq else None,
                "buying_power": snap["account"].get("buying_power"), "open_orders": len(snap["open_orders"])}

    # ------------------------------------------------------------------ proposals
    def proposals(self) -> dict:
        """latest status of every proposal, from the journal"""
        out = {}
        for r in self.j.records():
            d = r["data"]
            if r["kind"] == "proposal":
                out[d["id"]] = dict(d, status="proposed", history=[{"at": r["ts"], "status": "proposed"}])
            elif r["kind"] in ("approve", "reject", "expire", "submit", "submit_refused", "order_status", "fill", "reconcile") and d.get("id") in out:
                p = out[d["id"]]
                st = {"approve": "approved", "reject": "rejected", "expire": "expired", "submit": "submitted", "submit_refused": "refused at submission",
                      "order_status": d.get("status"), "fill": "filled" if d.get("complete") else "partially filled", "reconcile": "reconciled"}[r["kind"]]
                p["status"] = st
                p["history"].append({"at": r["ts"], "status": st, **{k: v for k, v in d.items() if k not in ("id",)}})
        return out

    def propose(self, intel: dict | None = None, reason: str = "scheduled review") -> dict:
        """target from the company ranking applied to the ACTUAL broker portfolio; trades only where the change is
        material, passes risk checks and is worth its cost; otherwise NO ACTION (recorded)"""
        from .. import selection as SEL
        snap = self.sync()
        eq = snap["account"]["equity"] or 0.0
        cur = {s: p["weight"] or 0.0 for s, p in snap["positions"].items()}
        R = SEL.rank(self.docs)
        con = SEL.construct(R, held=cur)
        rows = con["rows"]
        fresh = self._freshness(R)
        tgt = con["target"]
        open_ids = {p["id"] for p in self.proposals().values() if p["status"] in ("proposed", "approved", "submitted", "partially filled") and p.get("origin", "selection") == "selection"}
        for pid in list(open_ids):                 # older open proposals are superseded (never executed twice)
            self.j.append("expire", {"id": pid, "reason": "superseded by a new proposal set"})
        made, trades_today = [], self._trades_today()
        open_symbols = {o.get("symbol") for o in snap["open_orders"]}
        blocked_by_open = []
        keys = {p["key"] for p in self.proposals().values() if p.get("key")}
        mats = [e for e in (intel or {}).get("events", []) if e.get("materiality") in ("critical", "high")]
        for s in sorted(set(cur) | set(tgt), key=lambda s: -abs(tgt.get(s, 0) - cur.get(s, 0))):
            d = tgt.get(s, 0.0) - cur.get(s, 0.0)
            if abs(d) < MIN_TRADE_W:
                continue
            if s in open_symbols:
                blocked_by_open.append(s)
                continue
            r = rows.get(s) or {}
            # Prefer a fresh broker quote for every proposed instrument. Production
            # close is context only and must not be treated as an execution quote.
            broker_quote = self.b.price(s)
            held_quote = snap["positions"].get(s) or {}
            px = (broker_quote[0] if broker_quote else None) or held_quote.get("price")
            if not px:
                continue
            qty = math.floor(abs(d) * eq / px)
            if qty < 1:
                continue
            side = "BUY" if d > 0 else "SELL"
            if side == "SELL":
                qty = min(qty, int(snap["positions"].get(s, {}).get("quantity", 0)))
                if qty < 1:
                    continue
            action = "INITIATE" if s not in cur else "CLOSE" if s not in tgt else "INCREASE" if d > 0 else "REDUCE"
            o = Order(s, side, float(qty), "LMT", round(px * (1.005 if side == "BUY" else 0.995), 2))
            quote_time = broker_quote[1] if broker_quote else held_quote.get("price_as_of")
            qage = quote_age_minutes(quote_time, self.clock())
            ctx = self._ctx(snap, rows, s, px, qty, trades_today + len(made), qage)
            o.key = pid = "P" + hashlib.sha256(f"{s}{side}{qty}{snap['at']}".encode()).hexdigest()[:10]
            checks = self.risk.check(o, ctx) + fresh
            if side == "BUY" and qty * px > (snap["account"].get("buying_power") or snap["account"].get("cash") or 0):
                checks.append("insufficient buying power")
            ev = [e for e in mats if s in e.get("tickers", [])]
            after = dict(cur, **{s: tgt.get(s, 0.0)})
            prop = {"id": pid, "key": pid, "created": snap["at"], "expires": utc(self.clock() + timedelta(minutes=PROPOSAL_TTL_MIN)), "action": action,
                    "symbol": s, "side": side, "quantity": qty, "order_type": "LMT", "limit_price": o.limit_price, "reference_price": px,
                    "weight_now": cur.get(s, 0.0), "weight_target": tgt.get(s, 0.0), "value": qty * px, "trigger": reason,
                    "rationale": con["notes"].get(s, ""), "evidence": {"rank": r.get("rank"), "score": r.get("score"), "components": r.get("components"),
                    "value_per_share": r.get("value"), "bear": r.get("bear"), "bull": r.get("bull"), "valuation_date": r.get("valuation_date"),
                    "expected_returns": {"base": r.get("er_base"), "bear": r.get("er_bear")}, "confidence": r.get("confidence_label"),
                    "thesis": r.get("thesis"), "sector": r.get("sector"),
                    "events": [{"headline": e["headline"], "materiality": e["materiality"], "evidence": e["evidence"], "sources": len(e["sources"])} for e in ev][:3]},
                    "expected_return": r.get("er_base"), "downside": r.get("er_bear"), "confidence": r.get("confidence_label"),
                    "risks": [f"worst macro stress {r['worst_stress']:+.1%}" if r.get("worst_stress") is not None else None, r.get("implied")],
                    "portfolio_impact": {"weight": [cur.get(s, 0.0), tgt.get(s, 0.0)], "cash_after": (snap["account"].get("cash") or 0) - (1 if side == "BUY" else -1) * qty * px,
                                          "portfolio_risk": con.get("risk")},
                    "risk_checks": checks or ["passed"], "eligible_for_approval": not checks, "model": {"selection": SEL.SCORE_VERSION, "desk": VERSION}, "origin": "selection",
                    "uncertainty": "valuation model conservative vs market (ranking uses percentiles); expected return is the convergence case, not a forecast"}
            prop["risks"] = [x for x in prop["risks"] if x]
            self.j.append("proposal", prop)
            regime = None
            data_path = self.docs / "data.json"
            if data_path.exists():
                try:
                    regime = json.loads(data_path.read_text(encoding="utf-8")).get("regime")
                except (OSError, ValueError):
                    regime = None
            self.learning.thesis(prop, regime)
            made.append(prop)
        summary = {"at": snap["at"], "reason": reason, "proposals": len(made), "approvable": sum(p["eligible_for_approval"] for p in made),
                   "decision": "NO ACTION: holdings are within their bands of the target, or changes are not worth trading" if not made else "trades proposed for approval",
                   "portfolio_risk_target": con.get("risk"), "stress_target": con.get("stress"),
                   "coverage": R.get("coverage"), "open_orders": len(snap["open_orders"]), "cash": snap["account"].get("cash"),
                   "buying_power": snap["account"].get("buying_power"),
                   "symbols_held_by_open_orders": sorted(set(blocked_by_open))}
        self.j.append("proposal_run", summary)
        return {"summary": summary, "proposals": made}

    def propose_from(self, origin: str, targets: list[dict], reason: str) -> dict:
        """standardized proposals from another decision source (e.g. the rules engine). targets: [{symbol, target_weight,
        action, reason, expected_return, decision}]. The same path as the desk's own proposals: actual broker portfolio,
        the same RiskManager checks, buying power, idempotency key, expiry, journal and human approval. Supersedes only
        this origin's open proposals. Nothing is sent here."""
        if origin == "selection":
            raise ValueError("origin 'selection' is reserved for the desk's own proposals")
        snap = self.sync()
        eq = snap["account"]["equity"] or 0.0
        cur = {s: p["weight"] or 0.0 for s, p in snap["positions"].items()}
        try:
            from .. import selection as SEL
            Rk = SEL.rank(self.docs)
            rows = SEL.construct(Rk, held=cur)["rows"]
        except Exception:  # noqa: BLE001 - context only
            Rk, rows = None, {}
        for p in self.proposals().values():
            if p.get("origin") == origin and p["status"] in ("proposed", "approved"):
                self.j.append("expire", {"id": p["id"], "reason": f"superseded by a new {origin} proposal set"})
        made, trades_today = [], self._trades_today()
        for t in targets:
            s, tw = t["symbol"], float(t["target_weight"])
            d = tw - cur.get(s, 0.0)
            r = rows.get(s) or {}
            q = self.b.price(s) if abs(d) >= MIN_TRADE_W else None
            px = (snap["positions"].get(s) or {}).get("price") or (q[0] if q else None) or r.get("price") or t.get("price")
            if abs(d) < MIN_TRADE_W or not px:
                continue
            qty = math.floor(abs(d) * eq / px)
            side = "BUY" if d > 0 else "SELL"
            if side == "SELL":
                qty = min(qty, int(snap["positions"].get(s, {}).get("quantity", 0)))
            if qty < 1:
                continue
            o = Order(s, side, float(qty), "LMT", round(px * (1.005 if side == "BUY" else 0.995), 2))
            o.key = pid = "P" + hashlib.sha256(f"{origin}{s}{side}{qty}{snap['at']}".encode()).hexdigest()[:10]
            q2 = self.b.price(s)
            ctx = self._ctx(snap, rows, s, px, float(qty), trades_today + len(made), quote_age_minutes(q2[1], self.clock()) if q2 else None)
            ctx["expected_return"] = t.get("expected_return", ctx["expected_return"])
            if ctx.get("adv_value") is None:
                ctx["adv_value"] = t.get("adv_value")               # the source's liquidity estimate when the ranking has none
            checks = self.risk.check(o, ctx) + self._freshness(Rk, t.get("data_date"))
            if side == "BUY" and qty * px > (snap["account"].get("buying_power") or snap["account"].get("cash") or 0):
                checks.append("insufficient buying power")
            action = "INITIATE" if s not in cur else "CLOSE" if tw == 0 else "INCREASE" if d > 0 else "REDUCE"
            prop = {"id": pid, "key": pid, "created": snap["at"], "expires": utc(self.clock() + timedelta(minutes=PROPOSAL_TTL_MIN)), "action": action,
                    "symbol": s, "side": side, "quantity": qty, "order_type": "LMT", "limit_price": o.limit_price, "reference_price": px,
                    "weight_now": cur.get(s, 0.0), "weight_target": tw, "value": qty * px, "trigger": reason, "origin": origin,
                    "rationale": t.get("reason", ""), "evidence": {"source_decision": t.get("decision"), "adv_value": t.get("adv_value"), "data_date": t.get("data_date")}, "expected_return": t.get("expected_return"),
                    "downside": None, "confidence": None, "risks": [], "portfolio_impact": {"weight": [cur.get(s, 0.0), tw],
                    "cash_after": (snap["account"].get("cash") or 0) - (1 if side == "BUY" else -1) * qty * px},
                    "risk_checks": checks or ["passed"], "eligible_for_approval": not checks, "model": {"origin": origin, "desk": VERSION},
                    "uncertainty": "rules-engine decision; expected return is the engine's base case, not a calibrated forecast"}
            self.j.append("proposal", prop)
            made.append(prop)
        summary = {"at": snap["at"], "origin": origin, "reason": reason, "proposals": len(made), "approvable": sum(p["eligible_for_approval"] for p in made)}
        self.j.append("proposal_run", summary)
        return {"summary": summary, "proposals": made}

    def _trades_today(self) -> int:
        d = utc(self.clock())[:10]
        return sum(1 for r in self.j.records("submit") if r["ts"][:10] == d)

    def _data_age_days(self, R: dict | None = None, date: str | None = None) -> float | None:
        """age in days of the data the proposal rests on: the production adapter's `generated` timestamp (the data.json
        build the desk proposes from), or a proposal source's own data date; unknown age fails the check"""
        try:
            if date is None and R is None:
                from .. import selection as SEL
                R = SEL.rank(self.docs)
            raw = str(date or R.get("market_date") or R.get("generated")).replace("Z", "+00:00")
            t = datetime.fromisoformat(raw)
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return max(0.0, (self.clock() - t).total_seconds() / 86400)
        except Exception:  # noqa: BLE001
            return None

    def _freshness(self, R: dict | None = None, date: str | None = None) -> list[str]:
        """the source's data date when it has one (rules engine: its intelligence snapshot), else the ranking's market date"""
        a = self._data_age_days(R, date)
        if a is None or a > self.risk.L.max_data_age_days:
            return [f"intelligence snapshot stale ({'unknown age' if a is None else f'{a:.1f} days'}; limit {self.risk.L.max_data_age_days:g} days)"]
        return []

    def recheck(self, p: dict, snap: dict | None = None) -> list[str]:
        """re-run EVERY eligibility check for a proposal against the current account, quote and data: risk limits
        (position, sector, currency, gross / net exposure, liquidity, expected return after costs, quote age), data
        freshness, buying power. Used at approval and again at submission: an earlier pass is never trusted."""
        snap = snap or self.sync()
        try:
            from .. import selection as SEL
            Rk = SEL.rank(self.docs)
            rows = SEL.construct(Rk, held={s: v["weight"] or 0.0 for s, v in snap["positions"].items()})["rows"]
        except Exception:  # noqa: BLE001
            Rk, rows = None, {}
        q = self.b.price(p["symbol"])
        px = q[0] if q else p["reference_price"]
        o = Order(p["symbol"], p["side"], float(p["quantity"]), p["order_type"], p["limit_price"], key=p["key"])
        qage = quote_age_minutes(q[1], self.clock()) if q else None            # the release's quote-age rule
        # the daily ceiling and duplicates are checked separately at submission (trades_today = 0 here)
        ctx = self._ctx(snap, rows, p["symbol"], px, float(p["quantity"]), 0, qage)
        if p.get("expected_return") is not None and p.get("origin", "selection") != "selection":
            ctx["expected_return"] = p["expected_return"]
        if ctx.get("adv_value") is None:
            ctx["adv_value"] = (p.get("evidence") or {}).get("adv_value") or p.get("adv_value")
        why = self.risk.check(o, ctx) + self._freshness(Rk, (p.get("evidence") or {}).get("data_date") if p.get("origin", "selection") != "selection" else None)
        if p["side"] == "BUY" and p["quantity"] * px > (snap["account"].get("buying_power") or snap["account"].get("cash") or 0):
            why.append("insufficient buying power")
        return why

    def _ctx(self, snap, rows, s, px, quantity, trades_today, quote_age_min):
        eq = snap["account"]["equity"] or 1.0
        r = rows.get(s) or {}
        from .broker import ib_commission
        notional = max(float(quantity) * float(px), 1e-9)
        estimated_cost = 0.005 + ib_commission(quantity, px) / notional
        effective_positions = {k: float(v["value"] or 0) for k, v in snap["positions"].items()}
        for pending in snap["open_orders"]:
            sym = pending.get("symbol")
            px_pending = pending.get("limit_price") or (rows.get(sym) or {}).get("price")
            if sym and px_pending:
                signed = 1 if pending.get("side") == "BUY" else -1
                effective_positions[sym] = effective_positions.get(sym, 0.0) + signed * float(pending.get("quantity") or 0) * float(px_pending)
        return {"equity": eq, "positions": effective_positions, "sector_of": {k: (rows.get(k) or {}).get("archetype") for k in set(effective_positions) | {s}},
                "currency_of": {k: (rows.get(k) or {}).get("currency_exposure") or v.get("currency", "USD")
                                for k, v in snap["positions"].items()} | {s: (r.get("currency_exposure") or "USD")},
                "base": snap["account"].get("currency") or "USD", "price": px,
                "quote_age_min": quote_age_min, "adv_value": r.get("adv"), "trades_today": trades_today, "keys_today": set(),
                "expected_return": r.get("er_base"), "est_cost_pct": estimated_cost}

    # ------------------------------------------------------------------ human decision
    def decide(self, pid: str, approve: bool, note: str = "", by: str = "owner (CLI)") -> dict:
        p = self.proposals().get(pid)
        if not p:
            raise KeyError(pid)
        if p["status"] != "proposed":
            raise ValueError(f"{pid} is {p['status']}; only 'proposed' can be decided")
        if approve and not p["eligible_for_approval"]:
            raise ValueError(f"{pid} failed risk checks: {p['risk_checks']}")
        if approve and utc(self.clock()) > p["expires"]:
            raise ValueError(f"{pid} has expired")
        if approve:
            why = self.recheck(p)
            if why:                                               # eligible when proposed, not now: refused and journalled
                self.j.append("approve_refused", {"id": pid, "reasons": why, "by": by})
                raise ValueError(f"{pid} no longer passes risk checks: {why}")
        self.j.append("approve" if approve else "reject", {"id": pid, "note": note, "by": by})
        self.learning.decision(pid, "approve" if approve else "reject", note, by)
        return self.proposals()[pid]

    # ------------------------------------------------------------------ execution (approved only)
    def submit(self) -> list[dict]:
        out = []
        if self.risk.kill_switch() or self.risk.paused():
            return [{"refused": "kill switch or pause is on: nothing sent"}]
        snap = self.sync()
        broker_keys = {o.get("key") for o in snap["open_orders"]} | {self._key_of(f) for f in snap["fills"]}
        now = self.clock()
        for p in self.proposals().values():
            if p["status"] != "approved":
                continue
            why = []
            if utc(now) > p["expires"]:
                self.j.append("expire", {"id": p["id"], "reason": "approval came after the proposal expired"})
                continue
            if p["key"] in broker_keys or any(r["data"].get("id") == p["id"] for r in self.j.records("submit")):
                why.append("duplicate: an order for this proposal already exists")
            px = self.b.price(p["symbol"])
            if not px:
                why.append("no current price")
            elif quote_age_minutes(px[1], now) is None or quote_age_minutes(px[1], now) > self.risk.L.max_quote_age_minutes:
                why.append("no current quote timestamp or quote is stale")
            elif abs(px[0] / p["reference_price"] - 1) > MAX_DRIFT:
                why.append(f"price moved {px[0] / p['reference_price'] - 1:+.1%} since the proposal (> {MAX_DRIFT:.0%}): re-propose")
            if self._trades_today() >= self.risk.L.max_trades_per_day:
                why.append(f"daily ceiling of {self.risk.L.max_trades_per_day} orders reached")
            why += [w for w in self.recheck(p, snap) if w not in why and not w.startswith("insufficient buying power")]
            if p["side"] == "BUY" and p["quantity"] * (px[0] if px else p["reference_price"]) > (snap["account"].get("buying_power") or snap["account"].get("cash") or 0):
                why.append("insufficient buying power now")
            if why:
                self.j.append("submit_refused", {"id": p["id"], "reasons": why})
                out.append({"id": p["id"], "refused": why})
                continue
            o = Order(p["symbol"], p["side"], float(p["quantity"]), p["order_type"], p["limit_price"], key=p["key"], reason=p["action"])
            appr = [r for r in self.j.records("approve") if r["data"].get("id") == p["id"]][-1]
            try:
                o = self.b.place(o, approval={"kind": "approve", "id": p["id"], "hash": appr["hash"], "by": appr["data"].get("by")})
            except Exception as e:  # noqa: BLE001 - recorded; not retried automatically
                self.j.append("submit_refused", {"id": p["id"], "reasons": [f"broker error: {type(e).__name__}: {e}"[:200]]})
                out.append({"id": p["id"], "refused": [str(e)[:200]]})
                continue
            self.j.append("submit", {"id": p["id"], "order_id": o.id, "status": o.status, "symbol": o.symbol, "side": o.side, "quantity": o.quantity, "limit": o.limit_price})
            out.append({"id": p["id"], "order_id": o.id, "status": o.status})
        return out

    @staticmethod
    def _key_of(f: dict) -> str | None:
        return f.get("key")

    def monitor(self) -> dict:
        """order status and fills from IBKR; reconcile filled quantities against what was approved"""
        snap = self.sync()
        subs = {r["data"]["order_id"]: r["data"] for r in self.j.records("submit")}
        open_ids = {str(o["id"]) for o in snap["open_orders"]}
        logged = {(r["data"]["order_id"], r["data"].get("fill_time")) for r in self.j.records("fill")}
        filled_qty: dict[str, float] = {}
        for f in snap["fills"]:
            if f["order_id"] in subs:
                filled_qty[f["order_id"]] = filled_qty.get(f["order_id"], 0.0) + f["quantity"]
                if (f["order_id"], f["time"]) not in logged:
                    s = subs[f["order_id"]]
                    self.j.append("fill", {"id": s["id"], "order_id": f["order_id"], "quantity": f["quantity"], "price": f["price"], "commission": f["commission"],
                                           "fill_time": f["time"], "complete": filled_qty[f["order_id"]] >= s["quantity"] - 1e-9})
        props = self.proposals()
        rec = []
        for oid, s in subs.items():
            p = props.get(s["id"]) or {}
            q = filled_qty.get(oid, 0.0)
            if oid not in open_ids and q < s["quantity"] - 1e-9 and p.get("status") not in ("cancelled / unfilled", "reconciled"):
                self.j.append("order_status", {"id": s["id"], "order_id": oid, "status": "cancelled / unfilled", "filled": q})
            if q >= s["quantity"] - 1e-9 and p.get("status") != "reconciled":
                held = snap["positions"].get(s["symbol"], {}).get("quantity", 0.0)
                self.j.append("reconcile", {"id": s["id"], "order_id": oid, "filled": q, "broker_position_after": held})
                rec.append({"id": s["id"], "symbol": s["symbol"], "filled": q, "position": held})
        self.observe_learning()
        return {"reconciled": rec, "open_orders": len(snap["open_orders"])}

    def observe_learning(self) -> dict:
        """Persist one broker mark per calendar day and evaluate matured decisions in shadow mode."""
        now = self.clock()
        ps = self.proposals()
        active = {"proposed", "approved", "rejected", "submitted", "partially filled", "filled", "reconciled", "refused at submission"}
        for p in ps.values():
            if p["status"] not in active:
                continue
            q = self.b.price(p["symbol"])
            if q:
                self.learning.mark(p["id"], p["symbol"], q[0], now)
        return self.learning.report(ps, now)

    # ------------------------------------------------------------------ state for the website
    def state(self, intel: dict | None = None) -> dict:
        snap = json.loads((self.dir / "broker_snapshot.json").read_text()) if (self.dir / "broker_snapshot.json").exists() else None
        ver = self.j.verify()
        runs = self.j.records("proposal_run")
        proposals = self.proposals()
        learning = self.learning.report(proposals, self.clock())
        return {"generated": utc(self.clock()), "broker": snap, "proposals": sorted(proposals.values(), key=lambda p: p["created"], reverse=True)[:60],
                "last_proposal_run": runs[-1]["data"] if runs else None, "journal_ok": ver.get("ok"), "kill_switch": self.risk.kill_switch(), "paused": self.risk.paused(),
                "limits": self.risk.describe(), "intelligence_health": (intel or {}).get("health"),
                "intelligence": {k: (intel or {}).get(k) for k in ("generated", "counts", "health", "thesis_reviews")} | {"events": ((intel or {}).get("events") or [])[:40]} if intel else None,
                "learning": learning,
                "health": {"last_broker_sync": snap and snap["at"], "last_proposal_run": runs[-1]["ts"] if runs else None,
                           "last_intelligence": (intel or {}).get("generated")}}


def publish(state: dict, url: str, token: str, access_id: str | None = None, access_secret: str | None = None, post=None) -> dict:
    """push the desk state to the owner API (Cloudflare D1 behind Access) and pull website approvals"""
    import requests
    h = {"Authorization": f"Bearer {token}", "content-type": "application/json"}
    if access_id and access_secret:
        h.update({"CF-Access-Client-Id": access_id, "CF-Access-Client-Secret": access_secret})
    post = post or requests.post
    r = post(url.rstrip("/") + "/api/desk/state", data=json.dumps(state, default=str), headers=h, timeout=30)
    return r.json() if r.status_code == 200 else {"error": f"HTTP {r.status_code}"}


def _broker(a):
    if a.broker == "ibkr":
        from .ibkr import IBKRBroker
        return IBKRBroker(port=a.port)
    from .broker import SimBroker
    return SimBroker()


def main(argv=None) -> int:
    load_local_desk_environment()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["sync", "propose", "approve", "reject", "submit", "monitor", "loop", "status", "kill", "resume"])
    ap.add_argument("id", nargs="?")
    ap.add_argument("--note", default="")
    ap.add_argument("--broker", choices=["ibkr", "sim"], default="ibkr")
    ap.add_argument("--port", type=int, default=4002)
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--state", type=Path, default=Path("paper/desk"))
    ap.add_argument("--every", type=int, default=600)
    ap.add_argument("--site", default=os.environ.get("MC_SITE_URL"))
    a = ap.parse_args(argv)
    d = Desk(_broker(a), a.docs, a.state)
    if a.cmd in ("kill", "resume"):
        d.risk.set_flag("KILL", a.cmd == "kill", a.note)
        if a.cmd == "kill":
            try:
                d.b.connect()
                d.b.cancel_all()
            except Exception as e:  # noqa: BLE001
                print(f"cancel_all failed: {e}")
        r = {"kill_switch": d.risk.kill_switch()}
    elif a.cmd == "sync":
        r = d.sync()
    elif a.cmd == "propose":
        r = d.propose(reason="manual")
    elif a.cmd in ("approve", "reject"):
        r = d.decide(a.id, a.cmd == "approve", a.note)
    elif a.cmd == "submit":
        r = d.submit()
    elif a.cmd == "monitor":
        r = d.monitor()
    elif a.cmd == "status":
        r = d.state()
    else:
        return loop(d, a)
    print(json.dumps(r, indent=1, default=str))
    return 0


def loop(d: Desk, a) -> int:
    """10-minute cycle. Expensive work is event- or calendar-driven: proposals on the first cycle of the US session day,
    on a new critical / high event affecting a held or top-ranked name, or weekly (Monday) as the strategic review."""
    import os
    from .. import intel_pipeline as IP
    last_prop_day = None
    while True:
        t0 = time.time()
        res = {"at": utc()}
        try:
            snap = d.sync()
            intel = IP.run(d.docs, d.dir / "intel", held={s: 1 for s in snap["positions"]})
            (d.dir / "intelligence.json").write_text(json.dumps(intel, default=str))
            for review in intel.get("thesis_reviews", []):
                d.learning.thesis_review(review)
            trig = [e for e in intel["events"] if e.get("new") and e["action"] == "thesis review"]
            day = utc()[:10]
            if last_prop_day != day or trig:
                why = "event: " + trig[0]["headline"][:80] if trig else ("weekly strategic review" if datetime.now(timezone.utc).weekday() == 0 else "daily portfolio review")
                res["propose"] = d.propose(intel, why)["summary"]
                last_prop_day = day
            if a.site and os.environ.get("DESK_TOKEN"):
                res["approvals"] = pull_approvals(d, a.site)
            res["submit"] = d.submit()
            res["monitor"] = d.monitor()
            if a.site and os.environ.get("DESK_TOKEN"):
                res["publish"] = publish(d.state(intel), a.site, os.environ["DESK_TOKEN"], os.environ.get("CF_ACCESS_CLIENT_ID"), os.environ.get("CF_ACCESS_CLIENT_SECRET"))
        except Exception as e:  # noqa: BLE001 - a failed cycle is recorded and the loop continues (safe failure)
            res["error"] = f"{type(e).__name__}: {e}"[:300]
            d.j.append("cycle_error", res)
        print(json.dumps(res, default=str)[:2000], flush=True)
        time.sleep(max(30, a.every - (time.time() - t0)))


def pull_approvals(d: Desk, site: str, get=None) -> list:
    """approvals clicked on the website (owner, behind Access) are applied here; each is still re-validated at submission"""
    import os
    import requests
    h = {"Authorization": f"Bearer {os.environ['DESK_TOKEN']}"}
    if os.environ.get("CF_ACCESS_CLIENT_ID"):
        h.update({"CF-Access-Client-Id": os.environ["CF_ACCESS_CLIENT_ID"], "CF-Access-Client-Secret": os.environ.get("CF_ACCESS_CLIENT_SECRET", "")})
    r = (get or requests.get)(site.rstrip("/") + "/api/desk/decisions", headers=h, timeout=30)
    out = []
    if r.status_code != 200:
        return [{"error": f"HTTP {r.status_code}"}]
    for x in r.json().get("decisions", []):
        try:
            d.decide(x["id"], x["decision"] == "approve", x.get("note", ""), by=f"owner (website, {x.get('by', '')})")
            out.append({"id": x["id"], "applied": x["decision"]})
        except (KeyError, ValueError) as e:
            out.append({"id": x["id"], "skipped": str(e)[:120]})
    return out


if __name__ == "__main__":
    raise SystemExit(main())
