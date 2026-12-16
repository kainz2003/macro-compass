"""The autonomous paper portfolio: one investment cycle per market day, executed without manual approval.

CYCLE (run after the US close on market date D; every step uses only data known at that time)
  1 integrity   verify the hash-chained ledger and replay it; any mismatch with the cached state halts trading
  2 settle      orders decided on an earlier date execute at the FIRST session open after the decision, at
                open x (1 +/- half-spread + slippage + square-root impact) plus commission; orders larger than 1% of
                20-day traded value fill partially (the remainder is cancelled and re-decided next cycle); an order
                without an executable price for 3 sessions is cancelled. Never filled at the decision-day close.
  3 income      dividends credited on the ex-date to shares held before it
  4 value       mark to market at the close of D (bars final only after the New York close)
  5 halts       stale data, missing prices for holdings, price-source disagreement, accounting failure, negative
                cash, implausible valuation move: no new risk; the daily report is still written
  6 evidence    signals, walk-forward IC evidence, governance locks, regime and macro context
  7 conviction  per asset: directional conviction, forecast confidence and portfolio suitability (kept separate)
  8 construct   policy portfolio + validated tilts + research sleeve, volatility target, drawdown and
                underperformance de-risking, hard limits; alternatives (passive policy, minimum variance,
                inverse volatility) are recorded every cycle and tracked as shadow portfolios
  9 decide      BUY / INCREASE / REDUCE / SELL / HOLD / NO TRADE with reasons; trades only outside rebalancing bands
                and, for active changes, only when the expected benefit exceeds twice the estimated cost
 10 record      ledger (decisions, orders, fills, dividends, cycle), forecast tracker, daily journal
Idempotent: a cycle for D runs once; re-runs only settle pending orders (each order fills once, by id).
Paper only: there is no broker connection in this package.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..history import clean, read_json, write_json_atomic
from ..trading.journal import Journal
from . import config as C
from . import signals as S
from .data import PriceBook, freshness, trading_days_between

CLASS_PRIOR = {"equity": 0.065, "government bonds": 0.04, "credit": 0.05, "cash": None, "commodities": 0.02, "currency": 0.0}


def _ts(now: datetime) -> str:
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")


def _h(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True, default=str).encode()).hexdigest()[:16]


def ledger_state(records: list[dict], capital: float) -> dict:
    """replay the ledger: cash and positions from the starting capital, fills and dividends"""
    cash, pos, cost_basis = capital, {}, {}
    for r in records:
        d = r["data"]
        if r["kind"] == "fill":
            q = d["quantity"] * (1 if d["side"] == "BUY" else -1)
            cash -= q * d["price"] + d["commission"]
            old = pos.get(d["symbol"], 0.0)
            if q > 0:
                cost_basis[d["symbol"]] = (cost_basis.get(d["symbol"], 0.0) * old + q * d["price"] + d["commission"]) / (old + q)
            pos[d["symbol"]] = old + q
            if abs(pos[d["symbol"]]) < 1e-9:
                pos.pop(d["symbol"]); cost_basis.pop(d["symbol"], None)
        elif r["kind"] == "dividend":
            cash += d["amount"]
        elif r["kind"] == "interest":
            cash += d["amount"]
        elif r["kind"] == "split" and d["symbol"] in pos:     # shares x ratio, cost per share / ratio; cash unchanged
            pos[d["symbol"]] *= d["ratio"]
            if d["symbol"] in cost_basis:
                cost_basis[d["symbol"]] /= d["ratio"]
    return {"cash": cash, "positions": pos, "avg_cost": cost_basis}


def cycle_dates(records: list[dict]) -> set:
    return {r["data"]["date"] for r in records if r["kind"] == "cycle"}


def open_orders(records: list[dict]) -> list[dict]:
    """orders without a fill or cancel, from the ledger alone (the cached state is never trusted for this)"""
    done = {r["data"]["order_id"] for r in records if r["kind"] in ("fill", "cancel")}
    return [r["data"] for r in records if r["kind"] == "order" and r["data"]["id"] not in done]


def lw_cov(R: np.ndarray) -> np.ndarray:
    """Ledoit-Wolf shrinkage to a scaled identity (same estimator as pf-core.mjs ledoitWolf)"""
    T, N = R.shape
    Z = R - R.mean(0)
    Sm = Z.T @ Z / T
    m = np.trace(Sm) / N
    d2 = ((Sm - m * np.eye(N)) ** 2).sum() / N
    b2 = min(sum(((np.outer(z, z) - Sm) ** 2).sum() for z in Z) / N / T ** 2, d2)
    dl = b2 / d2 if d2 > 0 else 1.0
    return dl * m * np.eye(N) + (1 - dl) * Sm


def min_variance(Cv: np.ndarray, cap: np.ndarray, iters: int = 2000) -> np.ndarray:
    n = len(Cv)
    w = np.full(n, 1 / n)
    step = 0.5 / max(np.abs(Cv).sum(1).max(), 1e-12)
    for _ in range(iters):
        v = w - step * 2 * Cv @ w
        lo, hi = v.min() - 1, v.max() + 1
        for _ in range(60):
            t = (lo + hi) / 2
            if np.clip(v - t, 0, cap).sum() > 1:
                lo = t
            else:
                hi = t
        nw = np.clip(v - (lo + hi) / 2, 0, cap)
        if np.abs(nw - w).max() < 1e-10:
            return nw
        w = nw
    return w


class Autopilot:
    def __init__(self, docs: Path, root: Path | None = None, now: datetime | None = None, replay: bool = False, out: Path | None = None,
                 extra_halts: list[str] | None = None, blocked: list[str] | None = None, splits: list[dict] | None = None):
        self.docs, self.now, self.replay = Path(docs), now or datetime.now(timezone.utc), replay
        self.extra_halts, self.blocked, self.splits = list(extra_halts or []), set(blocked or []), list(splits or [])
        self.cfg = C.load(root)
        self.dir = Path(out) if out else self.docs / "autopilot"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ledger = Journal(self.dir / "ledger.jsonl")
        self.journal_path = self.dir / "journal.jsonl"
        self.tracker_path = self.dir / "convictions.jsonl"
        self.state_path, self.hist_path = self.dir / "state.json", self.dir / "history.json"
        self.state = read_json(self.state_path, None) or {"version": C.VERSION, "created": _ts(self.now), "capital": self.cfg["starting_capital"],
                                                          "pending": [], "peak_nav": None, "last_cycle": None, "last_dividend_check": None, "halts": []}
        self.hist = read_json(self.hist_path, None) or {"nav": [], "weights": {}, "targets": {}}

    # ------------------------------------------------------------------ helpers
    def _append_text(self, path: Path, rec: dict) -> None:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True, default=str) + "\n")

    def _cost(self, sym: str, qty: float, price: float, pb: PriceBook) -> tuple[float, float]:
        """(price impact fraction, commission)"""
        c = self.cfg["costs"]
        cls = C.UNIVERSE.get(sym, ("equity",))[0]
        frac = (c["half_spread_bps"].get(cls, 3.0) + c["slippage_bps"]) / 1e4
        adv, vol = pb.adv_value(sym), pb.vol(sym)
        if adv and vol:
            frac += c["impact_k"] * vol / math.sqrt(252) * math.sqrt(abs(qty) * price / adv)
        com = min(max(c["commission_min"], c["commission_per_share"] * abs(qty)), 0.01 * abs(qty) * price) if qty else 0.0
        return frac, com

    # ------------------------------------------------------------------ cycle
    def run(self) -> dict:
        ts, cfg, L = _ts(self.now), self.cfg, self.cfg["limits"]
        syms = C.symbols(cfg)
        pb = PriceBook(self.docs, syms, self.now, asof_date=self.now.date().isoformat() if self.replay else None)
        bench = cfg["benchmarks"]["primary"]
        D = pb.last_date(bench) or pb.last_date("SPY")
        if D is None:
            return self._halt_only(ts, None, ["no benchmark price history: cannot determine the market date"])
        halts = ["paused by configuration (autopilot.json: \"paused\": true)"] if cfg.get("paused") else []
        if C.kill_switch():
            halts.append("kill switch engaged (AUTOPILOT_KILL_SWITCH): no new orders")
        if self.state.get("auto_paused"):
            halts.append(f"automatically paused: {self.state['auto_paused'].get('reason')} (resume with `python -m compass.autopilot resume`)")
        halts += self.extra_halts
        if (C.kill_switch() or self.state.get("auto_paused")) and self.ledger.verify()["ok"]:
            for o in open_orders(self.ledger.records()):    # stopping means no order may execute later at a stale price
                self.ledger.append("cancel", {"order_id": o["id"], "symbol": o["symbol"], "reason": "cancelled by kill switch / automatic pause"}, ts)
        chk = self.ledger.verify()
        recs = self.ledger.records()
        if chk["ok"]:
            for sp in self.splits:                     # confirmed corporate actions, applied once (ledger is the record)
                if not any(r["kind"] == "split" and r["data"]["symbol"] == sp["symbol"] and r["data"]["date"] == sp["date"] for r in recs):
                    self.ledger.append("split", sp, ts)
            recs = self.ledger.records()
            # the ledger, not the cached state, says which orders are open and which market dates already have a cycle
            self.state["pending"] = open_orders(recs)
        rep = ledger_state(recs, self.state["capital"])
        if not chk["ok"]:
            halts.append(f"ledger hash chain broken at record {chk.get('broken_at')}: trading stopped until reviewed")
        cached = self.state.get("positions")
        if chk["ok"] and cached is not None and (abs(self.state.get("cash", rep["cash"]) - rep["cash"]) > 0.01 or
                                   any(abs(cached.get(s, 0) - rep["positions"].get(s, 0)) > 1e-6 for s in set(cached) | set(rep["positions"]))):
            halts.append("portfolio accounting mismatch: cached state differed from the ledger replay; state rebuilt from the ledger, no new orders this cycle")
            self.ledger.append("reconcile", {"date": D, "cached_cash": self.state.get("cash"), "ledger_cash": rep["cash"],
                                             "cached_positions": cached, "ledger_positions": rep["positions"], "action": "state rebuilt from ledger"}, ts)
        if chk["ok"] and D not in cycle_dates(recs) and any(r["kind"] in ("order", "decision") and (r["data"].get("decision_date") or r["data"].get("date")) == D for r in recs):
            # an earlier run for D recorded orders but was interrupted before its cycle record: never decide twice
            self.ledger.append("recovery", {"date": D, "note": "interrupted cycle detected: orders already recorded; no new decision"}, ts)
            self.state.update(cash=rep["cash"], positions=rep["positions"], avg_cost=rep["avg_cost"], last_cycle=D)
            fills = self._settle(pb, ts) if not halts else []
            self._save()
            return {"status": "recovered_interrupted", "market_date": D, "fills": len(fills), "halts": halts}
        fills = self._settle(pb, ts) if not halts else []
        divs = self._dividends(pb, ts, D) if not halts else []
        rep = ledger_state(self.ledger.records(), self.state["capital"])
        self.state.update(cash=rep["cash"], positions=rep["positions"], avg_cost=rep["avg_cost"])
        if self.state.get("last_cycle") == D or (chk["ok"] and D in cycle_dates(self.ledger.records())):
            self.state["last_cycle"] = D
            self._save()
            self._intraday(pb, rep, fills)
            return {"status": "already_completed", "market_date": D, "fills": len(fills), "note": "cycle for this market date already recorded; pending orders settled only"}
        # ---- valuation and halts
        prices = {s: pb.close(s, D) for s in syms}
        held = {s: q for s, q in rep["positions"].items() if abs(q) > 1e-9}
        missing_held = [s for s in held if not prices.get(s) or pb.last_date(s) != D]
        if missing_held:
            halts.append(f"no close on {D} for held {', '.join(missing_held)}: valuation unreliable")
        if not self.replay:
            age = (self.now.date() - datetime.fromisoformat(D).date()).days
            if age > L["stale_days"]:
                halts.append(f"market data stale: latest final bar {D} is {age} days old")
            halts += self._disagreement(pb, D, held)
        nav = rep["cash"] + sum(q * (prices.get(s) or 0) for s, q in held.items())
        if rep["cash"] < -0.01:
            halts.append("negative cash: accounting or execution error")
        prev = self.hist["nav"][-1] if self.hist["nav"] else None
        if prev and prev[1] > 0:
            br = (pb.close(bench, D) or 0) / (pb.close(bench, prev[0]) or 1) - 1
            if abs(nav / prev[1] - 1 - br) > 0.15:
                halts.append(f"implausible valuation move ({nav / prev[1] - 1:+.1%} vs benchmark {br:+.1%}): unexpected result")
        self.state["peak_nav"] = max(self.state.get("peak_nav") or nav, nav)
        dd = nav / self.state["peak_nav"] - 1
        weights = {s: q * prices[s] / nav for s, q in held.items() if prices.get(s)} if nav > 0 else {}
        # ---- evidence, convictions, targets
        ctx = self._context(D)
        if halts:
            return self._finish(ts, D, nav, weights, dd, None, [], [], halts, ctx, fills, divs, pb)
        plan = self._plan(pb, D, nav, weights, dd, ctx)
        orders, decisions = self._decide(pb, D, nav, weights, plan)
        if self.blocked:                                # second-source failures: no new orders in those symbols
            for dcs in decisions:
                if dcs["asset"] in self.blocked and dcs["action"] in ("BUY", "INCREASE", "REDUCE", "SELL"):
                    dcs["action"], dcs["rationale"] = "NO TRADE", f"blocked: price not confirmed by the second source ({dcs['rationale']})"
                    dcs["reasons"] = ["price not confirmed by the second source"] + list(dcs.get("reasons") or [])
            orders = [o for o in orders if o["symbol"] not in self.blocked]
        return self._finish(ts, D, nav, weights, dd, plan, decisions, orders, [], ctx, fills, divs, pb)

    def _intraday(self, pb: PriceBook, rep: dict, fills: list[dict]) -> None:
        """between daily cycles: delayed intraday valuation and any fills at today's open (never a decision)"""
        p = self.dir / "latest.json"
        latest = read_json(p, None)
        if not latest:
            return
        q = (read_json(self.docs / "market/quotes.json", None) or {}).get("quotes") or {}
        val, missing, t = rep["cash"], [], None
        for s, n in rep["positions"].items():
            x = q.get(s) or {}
            px = x.get("intraday_last") or x.get("last")
            if px is None:
                missing.append(s)
                continue
            val += n * px
            t = max(t or "", x.get("intraday_time_utc") or x.get("retrieved_at") or "")
        latest["intraday"] = {"nav_estimate": None if missing else val, "as_of": t, "missing": missing, "cash": rep["cash"], "fills_today": fills,
                              "price_type": "delayed intraday quotes (~15 min, Yahoo); an estimate, not a close", "generated": _ts(self.now)}
        latest["pending_orders"] = self.state.get("pending", [])
        latest["positions_intraday"] = rep["positions"]
        write_json_atomic(p, clean(latest))

    # ------------------------------------------------------------------ steps
    def _settle(self, pb: PriceBook, ts: str) -> list[dict]:
        out, keep = [], []
        records = self.ledger.records()
        fill_records = [r for r in records if r["kind"] == "fill"]
        done = {r["data"]["order_id"] for r in records if r["kind"] in ("fill", "cancel")}
        cash = ledger_state(records, self.state["capital"])["cash"]

        # Count executions from the immutable ledger, not cached state. This
        # survives retries/recovery runs and resets naturally on each execution date.
        daily_fill_counts: dict[str, int] = {}
        for r in fill_records:
            execution_date = r["data"].get("execution_date")
            if not isinstance(execution_date, str) or len(execution_date) != 10:
                raise RuntimeError("cannot enforce daily trade limit: ledger fill has no valid execution_date")
            try:
                datetime.strptime(execution_date, "%Y-%m-%d")
            except ValueError as exc:
                raise RuntimeError(
                    f"cannot enforce daily trade limit: invalid fill execution_date {execution_date!r}"
                ) from exc
            daily_fill_counts[execution_date] = daily_fill_counts.get(execution_date, 0) + 1

        max_daily_trades = self.cfg["limits"].get("max_daily_trades")
        if isinstance(max_daily_trades, bool) or not isinstance(max_daily_trades, int) or max_daily_trades < 0:
            raise RuntimeError("invalid limits.max_daily_trades; expected a non-negative integer")

        for o in sorted(self.state.get("pending", []), key=lambda x: x["side"] != "SELL"):
            if o["id"] in done:
                continue
            px = pb.open_after(o["symbol"], o["decision_date"])
            if px is None:
                waited = trading_days_between(o["decision_date"], (pb.last_date("SPY") or o["decision_date"]))
                if waited >= self.cfg["limits"]["max_pending_sessions"]:
                    self.ledger.append("cancel", {"order_id": o["id"], "symbol": o["symbol"], "reason": f"no executable open price within {waited} sessions"}, ts)
                else:
                    keep.append(o)
                continue
            day, opn = px
            late = trading_days_between(o["decision_date"], day)
            if late > self.cfg["limits"]["max_pending_sessions"]:
                # trading was halted past the order's life: filling now at an old open would use hindsight
                self.ledger.append("cancel", {"order_id": o["id"], "symbol": o["symbol"], "reason": f"expired: first executable open {day} is {late} sessions after the decision"}, ts)
                continue
            # The first executable open is the only valid execution price for this
            # decision. If the daily cap is already reached, cancel and re-decide
            # next cycle rather than carrying a stale order forward.
            if daily_fill_counts.get(day, 0) >= max_daily_trades:
                self.ledger.append(
                    "cancel",
                    {
                        "order_id": o["id"],
                        "symbol": o["symbol"],
                        "reason": f"daily execution limit of {max_daily_trades} reached for {day}; re-decide next cycle",
                    },
                    ts,
                )
                continue

            qty = o["quantity"]
            if o["side"] == "SELL" and not self.cfg["limits"]["allow_short"]:
                qty = min(qty, ledger_state(self.ledger.records(), self.state["capital"])["positions"].get(o["symbol"], 0.0))
            adv = pb.adv_value(o["symbol"])
            cap_q = math.floor(self.cfg["limits"]["max_order_adv_share"] * adv / opn) if adv else qty
            partial = cap_q < qty
            qty = min(qty, max(cap_q, 0))
            frac, _ = self._cost(o["symbol"], qty, opn, pb)
            price = opn * (1 + frac if o["side"] == "BUY" else 1 - frac)
            if o["side"] == "BUY":
                _, com = self._cost(o["symbol"], qty, price, pb)
                afford = math.floor(max(0.0, cash - com - self.cfg["limits"]["min_cash"] * 0.0) / price)
                if afford < qty:
                    qty, partial = afford, True
            if qty <= 0:
                self.ledger.append("cancel", {"order_id": o["id"], "symbol": o["symbol"], "reason": "nothing executable (liquidity or cash)"}, ts)
                continue
            _, com = self._cost(o["symbol"], qty, price, pb)
            rec = {"order_id": o["id"], "symbol": o["symbol"], "side": o["side"], "quantity": float(qty), "price": round(price, 6), "reference_price": opn,
                   "reference": f"session open {day}", "execution_date": day, "decision_date": o["decision_date"], "decision_ts": o["decision_ts"],
                   "slippage_and_spread": round(frac, 6), "commission": round(com, 4), "cost": round(abs(qty) * opn * frac + com, 4),
                   "cash_impact": round(-(qty * price + com) if o["side"] == "BUY" else qty * price - com, 4),
                   "thesis_id": o.get("thesis_id"), "model_version": C.VERSION, "config_hash": self.cfg["hash"], "partial": partial, "time": day}
            self.ledger.append("fill", rec, ts)
            daily_fill_counts[day] = daily_fill_counts.get(day, 0) + 1
            cash += rec["cash_impact"]
            if partial and qty < o["quantity"]:
                self.ledger.append("cancel", {"order_id": o["id"] + "-rem", "symbol": o["symbol"], "reason": f"partial fill: {o['quantity'] - qty:.0f} shares not executed (liquidity / cash); re-decided next cycle"}, ts)
            out.append(rec)
        self.state["pending"] = keep
        return out

    def _dividends(self, pb: PriceBook, ts: str, D: str) -> list[dict]:
        last = self.state.get("last_dividend_check")
        out = []
        if last is None:
            self.state["last_dividend_check"] = D
            return out
        fills = self.ledger.records("fill")
        paid = {(r["data"]["symbol"], r["data"]["ex_date"]) for r in self.ledger.records("dividend")}
        for s in {f["data"]["symbol"] for f in fills}:
            for ex, amt in pb.dividends_between(s, last, D):
                if (s, ex) in paid:
                    continue
                q = sum(f["data"]["quantity"] * (1 if f["data"]["side"] == "BUY" else -1) for f in fills if f["data"]["symbol"] == s and f["data"]["execution_date"] < ex)
                if q > 0:
                    rec = {"symbol": s, "ex_date": ex, "per_share": amt, "shares": q, "amount": round(q * amt, 4), "note": "credited on the ex-date (cash); withholding tax not modelled"}
                    self.ledger.append("dividend", rec, ts)
                    out.append(rec)
        self.state["last_dividend_check"] = D
        return out

    def _disagreement(self, pb: PriceBook, D: str, held: dict) -> list[str]:
        q = (read_json(self.docs / "market/quotes.json", None) or {}).get("quotes") or {}
        bad = []
        for s in held:
            x = q.get(s) or {}
            if x.get("bar_date") == D and x.get("last") and pb.close(s, D):
                if abs(x["last"] / pb.close(s, D) - 1) > self.cfg["limits"]["price_disagreement"]:
                    bad.append(s)
        return [f"price sources disagree by more than {self.cfg['limits']['price_disagreement']:.0%} for {', '.join(bad)}"] if bad else []

    def _context(self, D: str) -> dict:
        fc = read_json(self.docs / "forecasts.json", None) or {}
        us = ((fc.get("economies") or {}).get("USA") or {}).get("regime") or {}
        ca = read_json(self.docs / "cross_asset.json", None) or {}
        gr = read_json(self.docs / "growth_risk.json", None) or {}
        gov = read_json(self.docs / "research/governance.json", None)
        sr = read_json(self.docs / "research/signal_research.json", None) or {}
        locked = {k for k, r in (sr.get("results") or {}).items() if r.get("locked") or (r.get("accepted") is False and "p_value" in r)}
        ap_locked = set((gov or {}).get("registry", {}).get("rejected_or_locked") or [])
        return {"growth_phase": (us.get("growth") or {}).get("phase"), "inflation_regime": (us.get("inflation") or {}).get("regime"),
                "credit": (us.get("credit") or {}).get("status") if isinstance(us.get("credit"), dict) else us.get("credit"),
                "liquidity": (us.get("liquidity") or {}).get("status") if isinstance(us.get("liquidity"), dict) else None,
                "rates": {k: (ca.get("rates") or {}).get(k) for k in ("y10", "slope_10y_3m", "real_10y", "term_premium_10y")},
                "credit_spreads": {k: (v or {}).get("oas") for k, v in (ca.get("credit") or {}).items() if isinstance(v, dict)},
                "growth_at_risk": ((gr.get("current") or {}).get("published") or {}).get("0.05"),
                "governance_available": gov is not None and gov.get("registry_chain_valid", False),
                "locked_signals": sorted({k for k, a in S.RESEARCH_ALIAS.items() if a in locked} | {k for k in S.SIGNALS if f"autopilot:{k}" in ap_locked}),
                "inputs_hash": _h([fc.get("meta", {}).get("generated"), ca.get("meta", {}).get("generated"), (gov or {}).get("generated"), sr.get("generated")])}

    def _plan(self, pb: PriceBook, D: str, nav: float, weights: dict, dd: float, ctx: dict) -> dict:
        cfg, L, A = self.cfg, self.cfg["limits"], self.cfg["active"]
        uni = [s for s in C.UNIVERSE if pb.has(s) and pb.last_date(s) == D and len(pb.closes(s)) >= 64]
        closes = {s: pb.closes(s) for s in uni}
        divs = {s: pb.div.get(s, []) for s in uni}
        dates = [d for d, _ in pb.closes(cfg["benchmarks"]["primary"]) or pb.closes("SPY")]
        risky = [s for s in uni if C.UNIVERSE[s][0] not in ("cash",)]
        vals = S.values_at({s: closes[s] for s in risky}, divs, {s: len(closes[s]) - 1 for s in risky})
        ev = S.evidence({s: closes[s] for s in risky}, divs, dates, D, A["prior_ic_sd"])
        locked = set(ctx["locked_signals"])
        if not ctx["governance_available"]:
            locked |= set(S.SIGNALS)                    # no governance output: validated tilts are switched off
        vw = S.validated(ev, locked)
        z = {k: S.zscores(v) for k, v in vals.items()}
        vol = {s: pb.vol(s) or 0.15 for s in uni}
        rf = self._rf()
        # expected returns: baseline prior + validated active view (Grinold: alpha = IC x sigma x z)
        er, act, research = {}, {}, {}
        for s in uni:
            cls = C.UNIVERSE[s][0]
            prior = rf if cls == "cash" else (CLASS_PRIOR.get(cls) if CLASS_PRIOR.get(cls) is not None else rf)
            a = sum(vw[k] * vol[s] * z[k].get(s, 0.0) for k in S.SIGNALS) if cls != "cash" else 0.0
            act[s], er[s] = a, prior + a
            zs = [z[k][s] for k in S.SIGNALS if s in z[k]]
            research[s] = float(np.mean(zs)) if zs and cls != "cash" else 0.0
        # underperformance rule (pre-registered): rolling information ratio vs the policy portfolio
        ir = self._rolling_ir(pb)
        scale_active = 1.0
        if ir is not None and ir <= A["underperf_ir_stop"]:
            scale_active = 0.0
        elif ir is not None and ir <= A["underperf_ir_halve"]:
            scale_active = 0.5
        policy = {s: w for s, w in cfg["policy"].items() if s in uni}
        policy_cash = 1 - sum(policy.values())

        def tilts(score: dict, budget: float) -> dict:
            out = {}
            for cls in {C.UNIVERSE[s][0] for s in score}:
                g = {s: score[s] / max(vol[s], 0.05) for s in score if C.UNIVERSE[s][0] == cls and cls != "cash"}
                if len(g) < 2:
                    continue
                m = np.mean(list(g.values()))
                for s, v in g.items():
                    out[s] = v - m
            tot = sum(abs(v) for v in out.values())
            if tot <= 1e-12 or budget <= 0:
                return {s: 0.0 for s in score}
            return {s: float(np.clip(v / tot * budget, -A["max_tilt_per_asset"], A["max_tilt_per_asset"])) for s, v in out.items()}
        t_val = tilts(act, A["tilt_budget"] * scale_active) if any(abs(v) > 0 for v in act.values()) else {}
        t_res = tilts(research, A["research_budget"] * scale_active)
        raw = {s: max(0.0, policy.get(s, 0.0) + t_val.get(s, 0.0) + t_res.get(s, 0.0)) for s in uni}
        # risk: covariance, volatility target, drawdown de-risking
        R = self._returns_matrix(pb, uni, 252)
        Cv = lw_cov(R) * 252 if R.shape[0] > 60 else np.diag([vol[s] ** 2 for s in uni])
        idx = {s: i for i, s in enumerate(uni)}

        def pvol(w: dict) -> float:
            v = np.array([w.get(s, 0.0) for s in uni])
            return float(math.sqrt(max(v @ Cv @ v, 0)))
        risk_scale = 1.0
        pv = pvol(raw)
        if pv > L["target_portfolio_vol"]:
            risk_scale = L["target_portfolio_vol"] / pv
        if dd <= -L["max_drawdown"]:
            risk_scale = min(risk_scale, 0.5)
        elif dd <= -L["derisk_drawdown"]:
            risk_scale = min(risk_scale, 0.75)
        cash_sym = "SHY" if "SHY" in uni else None
        tgt = {s: (w if C.UNIVERSE[s][0] == "cash" else w * risk_scale) for s, w in raw.items()}
        tgt = self._limits(tgt)
        resid = 1 - sum(tgt.values()) - L["min_cash"]
        if cash_sym and resid > 0:
            tgt[cash_sym] = tgt.get(cash_sym, 0.0) + resid
        # alternatives (recorded, tracked as shadow portfolios; never silently substituted)
        caps = np.array([L["max_position"] if s == "SPY" else L["max_position_narrow"] if C.UNIVERSE[s][0] == "equity" else 0.30 for s in uni])
        mv = min_variance(Cv, caps)
        iv = np.array([1 / max(vol[s], 0.02) for s in uni]); iv = iv / iv.sum()
        alts = {"chosen": {s: round(w, 5) for s, w in tgt.items() if w > 1e-5},
                "policy": {s: round(w, 5) for s, w in policy.items()},
                "min_variance": {s: round(float(mv[idx[s]]), 5) for s in uni if mv[idx[s]] > 1e-5},
                "inverse_vol": {s: round(float(iv[idx[s]]), 5) for s in uni}}
        alt_stats = {k: {"ex_ante_vol": pvol(w), "expected_return": sum(w.get(s, 0) * er.get(s, 0) for s in w)} for k, w in alts.items()}
        comp = {"policy": policy, "validated": {s: v for s, v in t_val.items() if v}, "research": {s: v for s, v in t_res.items() if v},
                "risk_scale": risk_scale, "policy_cash": policy_cash}
        conv = self._convictions(pb, D, uni, z, vw, ev, act, er, vol, tgt, weights, Cv, idx, ctx, research)
        return {"universe": uni, "excluded": sorted(set(C.UNIVERSE) - set(uni)), "evidence": ev, "validated_weights": vw, "locked": sorted(locked),
                "expected_return": er, "active": act, "research_score": research, "target": tgt, "components": comp, "alternatives": alts,
                "alternative_stats": alt_stats, "ex_ante_vol": pvol(tgt), "rolling_ir_vs_policy": ir, "active_scale": scale_active,
                "convictions": conv, "rf": rf, "vol": vol}

    def _limits(self, w: dict) -> dict:
        L = self.cfg["limits"]
        out = {}
        for s, x in w.items():
            cls, region, ccy, sector = C.UNIVERSE[s]
            cap = L["max_position"] if s == "SPY" else (L["max_sector"] if sector else L["max_country_non_us"] if cls == "equity" and region != "United States" else L["max_position_narrow"] if cls == "equity" else 0.30)
            out[s] = min(x, cap)
        non_base = sum(x for s, x in out.items() if C.UNIVERSE[s][2] not in ("USD",))
        if non_base > L["max_currency_non_base"]:
            k = L["max_currency_non_base"] / non_base
            out = {s: (x * k if C.UNIVERSE[s][2] != "USD" else x) for s, x in out.items()}
        tot = sum(out.values())
        if tot > 1 - L["min_cash"]:
            out = {s: x * (1 - L["min_cash"]) / tot for s, x in out.items()}
        return out

    def _returns_matrix(self, pb: PriceBook, uni: list[str], n: int) -> np.ndarray:
        cl = {s: dict(pb.closes(s, n + 1)) for s in uni}
        ds = sorted(set.intersection(*[set(v) for v in cl.values()])) if cl else []
        M = np.array([[cl[s][d] for s in uni] for d in ds]) if ds else np.zeros((0, len(uni)))
        return np.diff(np.log(M), axis=0) if len(M) > 1 else np.zeros((0, len(uni)))

    def _rf(self) -> float:
        p = read_json(self.docs / "research/pit/macro.json", None)
        try:
            from ..pit import PIT
            v = PIT(p).last("DGS3MO", self.now.date().isoformat()) if p else None
            return float(v[1]) / 100 if v else 0.0
        except Exception:  # noqa: BLE001
            return 0.0

    def _rolling_ir(self, pb: PriceBook) -> float | None:
        nav = self.hist["nav"]
        A = self.cfg["active"]
        if len(nav) < A["underperf_min_days"]:
            return None
        pol = {s: w for s, w in self.cfg["policy"].items() if pb.has(s)}
        act = []
        for (d0, v0, *_), (d1, v1, *_) in zip(nav[-A["underperf_min_days"] - 1:-1], nav[-A["underperf_min_days"]:]):
            br = sum(w * ((pb.close(s, d1) or 0) / (pb.close(s, d0) or 1) - 1) for s, w in pol.items())
            act.append(v1 / v0 - 1 - br)
        sd = float(np.std(act, ddof=1))
        return float(np.mean(act) / sd * math.sqrt(252)) if sd > 0 else None

    def _convictions(self, pb, D, uni, z, vw, ev, act, er, vol, tgt, weights, Cv, idx, ctx, research) -> dict:
        out = {}
        w_now = np.array([tgt.get(s, 0.0) for s in uni])
        port_var = float(w_now @ Cv @ w_now) or 1e-12
        for s in uni:
            cls, region, ccy, sector = C.UNIVERSE[s]
            sig = [(k, z[k][s], vw[k], ev[k]) for k in S.SIGNALS if s in z[k]]
            ic_eff = sum(v * zz for _, zz, v, _ in sig)
            p_up = 0.5 * (1 + math.erf(ic_eff / math.sqrt(2)))       # P(outperform its asset class over 21 days)
            directional = abs(2 * p_up - 1)
            nval = sum(1 for k in vw if vw[k] > 0)
            confidence = "insufficient (no validated signal)" if nval == 0 else ("high" if min(ev[k]["t"] for k in vw if vw[k] > 0) >= 3 else "medium")
            mret = sorted(math.log(b / a) for (_, a), (_, b) in zip(pb.closes(s)[:-21], pb.closes(s)[21:]))
            down = math.exp(mret[int(0.05 * len(mret))]) - 1 if len(mret) > 40 else None
            mc = float((Cv @ w_now)[idx[s]] / math.sqrt(port_var)) if port_var > 0 else None   # marginal contribution to volatility
            suit = "improves diversification" if mc is not None and mc < 0.6 * math.sqrt(port_var) else "adds concentrated risk" if mc is not None and mc > 1.4 * math.sqrt(port_var) else "neutral"
            direction = "long" if p_up > 0.55 else "underweight" if p_up < 0.45 else "neutral"
            supp = [f"{k.replace('_', ' ')} {'+' if zz > 0 else '-'}{abs(zz):.1f}σ ({'validated' if v > 0 else 'unvalidated'})" for k, zz, v, _ in sig if abs(zz) >= 0.5 and (zz > 0) == (research[s] >= 0)]
            con = [f"{k.replace('_', ' ')} {'+' if zz > 0 else '-'}{abs(zz):.1f}σ" for k, zz, v, _ in sig if abs(zz) >= 0.5 and (zz > 0) != (research[s] >= 0)]
            c = pb.closes(s)
            inval = []
            if len(c) >= 200:
                ma = sum(x for _, x in c[-200:]) / 200
                inval.append(f"close {'below' if c[-1][1] >= ma else 'above'} the 200-day average ({ma:.2f})")
            if s in weights or tgt.get(s, 0) > 0:
                inval.append(f"position falls more than {max(0.08, 2 * vol[s] / math.sqrt(12)):.0%} in a month (about two monthly standard deviations)")
            mu_m = er[s] / 12
            out[s] = {"asset": s, "class": cls, "region": region, "sector": sector, "currency": ccy, "direction": direction,
                      "directional_conviction": round(directional * 100, 1), "p_outperform_21d": round(p_up, 3),
                      "forecast_confidence": confidence, "portfolio_suitability": suit, "marginal_vol_contribution": mc,
                      "expected_return_annual": er[s], "expected_return_basis": "baseline prior" + (" + validated signals" if act.get(s) else ""),
                      "holding_period": "1-3 months (21-day review horizon)", "downside_1m_5pct": down,
                      "risk_reward": (mu_m / abs(down)) if down and mu_m > 0 else None, "supporting": supp[:4], "conflicting": con[:4],
                      "research_score": round(research[s], 3), "invalidation": inval, "regime": {k: ctx[k] for k in ("growth_phase", "inflation_regime")},
                      "data_quality": {"last_bar": pb.last_date(s), "history_days": len(c), "source": "Yahoo daily bars (end-of-day)"},
                      "timestamp": _ts(self.now), "data_vintage": D, "target_weight": round(tgt.get(s, 0.0), 5), "current_weight": round(weights.get(s, 0.0), 5)}
        return out

    def _decide(self, pb: PriceBook, D: str, nav: float, weights: dict, plan: dict) -> tuple[list[dict], list[dict]]:
        A, L = self.cfg["active"], self.cfg["limits"]
        tgt = plan["target"]
        initial = not weights
        decisions, orders = [], []
        deltas = {}
        for s in sorted(set(tgt) | set(weights)):
            if C.UNIVERSE.get(s, ("",))[0] == "cash" and s not in tgt:
                continue
            wt, wc = tgt.get(s, 0.0), weights.get(s, 0.0)
            d = wt - wc
            band = max(A["band_abs"], A["band_rel"] * wt)
            price = pb.close(s, D)
            frac, _ = self._cost(s, abs(d) * nav / price, price, pb) if price else (0.0, 0.0)
            cv = plan["convictions"].get(s, {})
            benefit = abs(d) * abs(plan["active"].get(s, 0.0)) * A["horizon_days"] / 252
            reasons = []
            if price is None:
                action, reasons = "NO TRADE", ["no executable price"]
            elif abs(d) < band and not (wt == 0 and wc > 0):
                action = "HOLD" if wc > 0 else "NO TRADE"
                reasons = [f"within the rebalancing band (|{d:+.2%}| < {band:.2%})"] if wc > 0 or wt > 0 else ["not in the target portfolio"]
            else:
                drift = abs(wc - (plan["components"]["policy"].get(s, 0.0) * plan["components"]["risk_scale"])) > band
                active_only = abs(plan["components"]["validated"].get(s, 0.0)) > 0 and not drift and not initial
                if active_only and benefit < A["cost_multiple"] * frac * abs(d):
                    action, reasons = "NO TRADE", [f"expected benefit {benefit:.3%} below {A['cost_multiple']:.0f}x estimated cost {frac * abs(d):.3%}"]
                else:
                    action = "BUY" if wc == 0 and d > 0 else "SELL" if wt == 0 else "INCREASE" if d > 0 else "REDUCE"
                    deltas[s] = d
            why = self._rationale(s, action, wc, wt, plan, reasons)
            decisions.append({"asset": s, "action": action, "current_weight": wc, "target_weight": wt, "rationale": why, "reasons": reasons,
                              "conviction": {k: cv.get(k) for k in ("direction", "directional_conviction", "forecast_confidence", "portfolio_suitability", "expected_return_annual")}})
        turn = sum(abs(v) for v in deltas.values())
        scale = 1.0
        if not initial and turn > L["max_daily_turnover"]:
            scale = L["max_daily_turnover"] / turn
            for dcs in decisions:
                if dcs["asset"] in deltas:
                    dcs["reasons"].append(f"scaled to {scale:.0%}: daily turnover limit {L['max_daily_turnover']:.0%}")
        est_cost = 0.0
        for s, d in deltas.items():
            price = pb.close(s, D)
            q = math.floor(abs(d) * scale * nav / price)
            if q < 1:
                continue
            frac, com = self._cost(s, q, price, pb)
            est_cost += q * price * frac + com
            if not initial and est_cost > L["max_daily_cost"] * nav:
                next(x for x in decisions if x["asset"] == s)["reasons"].append("blocked: daily transaction-cost limit reached")
                continue
            oid = f"{D}:{s}:{'BUY' if d > 0 else 'SELL'}"
            orders.append({"id": oid, "symbol": s, "side": "BUY" if d > 0 else "SELL", "quantity": float(q), "decision_date": D, "decision_ts": _ts(self.now),
                           "reference_close": price, "target_weight": plan["target"].get(s, 0.0), "thesis_id": f"{D}:{s}", "execution": "next session open (market-on-open)"})
        return orders, decisions

    def _rationale(self, s: str, action: str, wc: float, wt: float, plan: dict, reasons: list[str]) -> str:
        cv = plan["convictions"].get(s, {})
        comp = plan["components"]
        parts = []
        pw = comp["policy"].get(s, 0.0)
        if action in ("BUY", "INCREASE", "REDUCE", "SELL"):
            parts.append(f"{action.title()} {s} from {wc:.1%} to {wt:.1%}.")
            if pw:
                parts.append(f"Policy weight {pw:.1%}")
            if comp["validated"].get(s):
                parts.append(f"validated-signal tilt {comp['validated'][s]:+.1%}")
            if comp["research"].get(s):
                parts.append(f"research-sleeve tilt {comp['research'][s]:+.1%} (unvalidated, small by design)")
            if comp["risk_scale"] < 0.999:
                parts.append(f"risk scaled to {comp['risk_scale']:.0%} (volatility target / drawdown rule)")
            if cv.get("supporting"):
                parts.append("supporting: " + "; ".join(cv["supporting"][:2]))
            if cv.get("conflicting"):
                parts.append("conflicting: " + "; ".join(cv["conflicting"][:2]))
            if cv.get("invalidation"):
                parts.append("would change if: " + cv["invalidation"][0])
            return " ".join(parts[:1]) + " " + ", ".join(parts[1:]) + "."
        return f"{action.title()} {s} at {wc:.1%} (target {wt:.1%}): " + "; ".join(reasons or ["no change warranted"]) + "."

    # ------------------------------------------------------------------ records
    def _halt_only(self, ts, D, halts):
        rec = {"date": D, "ts": ts, "status": "halted", "halts": halts}
        self._append_text(self.journal_path, {"date": D, "ts": ts, "status": "halted", "summary": "No investment cycle: " + "; ".join(halts), "halts": halts})
        self.ledger.append("halt", rec, ts)
        self._save()
        return rec

    def _finish(self, ts, D, nav, weights, dd, plan, decisions, orders, halts, ctx, fills, divs, pb) -> dict:
        prev_conv = {}
        if self.tracker_path.exists():
            for line in self.tracker_path.read_text().splitlines()[-200:]:
                r = json.loads(line)
                prev_conv[r["asset"]] = r
        if halts:
            self.ledger.append("halt", {"date": D, "reasons": halts}, ts)
            self.state["halts"] = halts
        else:
            self.state["halts"] = []
            for o in orders:
                self.ledger.append("order", o, ts)
            self.state["pending"] = [o for o in self.state.get("pending", []) if o["symbol"] not in {x["symbol"] for x in orders}] + orders
            for dcs in decisions:                 # holds are summarised in the journal; every action and reasoned no-trade is ledgered
                if dcs["action"] != "HOLD" and not (dcs["action"] == "NO TRADE" and dcs["reasons"] and dcs["reasons"][0].startswith("not in the target")):
                    self.ledger.append("decision", {"date": D, **dcs}, ts)
            for s, c in plan["convictions"].items():
                self._append_text(self.tracker_path, {"date": D, "ts": ts, "asset": s, "class": c["class"], "horizon_days": 21,
                                                      "p_outperform_21d": c["p_outperform_21d"], "directional_conviction": c["directional_conviction"],
                                                      "expected_return_annual": c["expected_return_annual"], "research_score": c["research_score"],
                                                      "reference_close": pb.close(s, D), "regime": c["regime"], "model_version": C.VERSION,
                                                      "validated_signals": [k for k, v in plan["validated_weights"].items() if v > 0]})
            self.hist["targets"][D] = {"components": plan["components"], "alternatives": plan["alternatives"]}
        self.hist["nav"].append([D, nav, self.state["cash"], nav - self.state["cash"]])
        self.hist["weights"][D] = {s: round(w, 6) for s, w in weights.items()}
        changes = []
        if plan:
            for s, c in plan["convictions"].items():
                p = prev_conv.get(s)
                if p and abs(c["directional_conviction"] - p["directional_conviction"]) >= 10:
                    changes.append(f"{s} conviction {p['directional_conviction']:.0f} -> {c['directional_conviction']:.0f}")
        from .monitor import build as monitor_build
        mon = monitor_build(self.docs, pb, D, self.now, self.cfg, write_to=self.dir / "monitor.json")
        entry = {"date": D, "ts": ts, "status": "halted" if halts else "completed", "nav": nav, "drawdown": dd, "halts": halts,
                 "markets": mon.get("headlines", [])[:6], "news": mon.get("news", [])[:5],
                 "regime": {k: ctx[k] for k in ("growth_phase", "inflation_regime", "credit", "growth_at_risk")},
                 "fills": [{k: f[k] for k in ("symbol", "side", "quantity", "price", "cost", "execution_date")} for f in fills],
                 "dividends": divs, "orders": [{k: o[k] for k in ("symbol", "side", "quantity")} for o in orders],
                 "trades": [{"asset": d["asset"], "action": d["action"], "from": d["current_weight"], "to": d["target_weight"], "why": d["rationale"]} for d in decisions if d["action"] in ("BUY", "INCREASE", "REDUCE", "SELL")],
                 "no_trade": [{"asset": d["asset"], "why": d["rationale"]} for d in decisions if d["action"] == "NO TRADE" and d["reasons"] and "not in the target" not in d["reasons"][0]][:8],
                 "conviction_changes": changes,
                 "risks": self._risks(plan, dd, halts),
                 "summary": self._summary(D, nav, halts, decisions, orders, fills, plan, mon)}
        self._append_text(self.journal_path, entry)
        self.ledger.append("cycle", {"date": D, "status": entry["status"], "nav": round(nav, 2), "orders": len(orders), "fills": len(fills),
                                     "config_hash": self.cfg["hash"], "model_version": C.VERSION, "inputs_hash": ctx["inputs_hash"]}, ts)
        self.state.update(last_cycle=D, last_cycle_ts=ts, last_nav=nav)
        self._save()
        latest = {"generated": ts, "market_date": D, "status": entry["status"], "nav": nav, "capital": self.state["capital"], "cash": self.state["cash"],
                  "invested": nav - self.state["cash"], "drawdown": dd, "positions": self._positions(pb, D, nav),
                  "pending_orders": self.state["pending"], "today": entry, "halts": halts,
                  "convictions": sorted((plan or {}).get("convictions", {}).values(), key=lambda c: -c["directional_conviction"]),
                  "plan": None if not plan else {k: plan[k] for k in ("excluded", "evidence", "validated_weights", "locked", "alternatives", "alternative_stats", "ex_ante_vol", "rolling_ir_vs_policy", "active_scale", "rf")},
                  "freshness": freshness(self.docs, self.now), "limits": self.cfg["limits"], "config_hash": self.cfg["hash"], "version": C.VERSION,
                  "ledger": self.ledger.verify(), "mode": "historical replay (backtest)" if self.replay else "paper (simulated, no broker)"}
        write_json_atomic(self.dir / "latest.json", clean(latest))
        from .performance import build as perf_build
        perf_build(self.docs, self.dir, pb, self.cfg, self.now)
        return {"status": entry["status"], "market_date": D, "nav": nav, "orders": len(orders), "fills": len(fills), "halts": halts}

    def _positions(self, pb, D, nav):
        out = []
        for s, q in sorted(self.state["positions"].items()):
            px = pb.close(s, D)
            ac = self.state["avg_cost"].get(s)
            out.append({"symbol": s, "quantity": q, "price": px, "value": q * px if px else None, "weight": q * px / nav if px and nav else None,
                        "avg_cost": ac, "unrealised_pnl": (px - ac) * q if px and ac else None, "class": C.UNIVERSE.get(s, ("?",))[0],
                        "region": C.UNIVERSE.get(s, ("", "?"))[1], "currency": C.UNIVERSE.get(s, ("", "", "?"))[2], "price_date": pb.last_date(s)})
        return out

    def _risks(self, plan, dd, halts):
        r = [f"HALT: {h}" for h in halts]
        if plan:
            L = self.cfg["limits"]
            r.append(f"ex-ante volatility {plan['ex_ante_vol']:.1%} (target {L['target_portfolio_vol']:.0%}, limit {L['max_portfolio_vol']:.0%})")
            if plan["rolling_ir_vs_policy"] is not None:
                r.append(f"6-month information ratio vs policy {plan['rolling_ir_vs_policy']:+.2f}" + (" — active risk reduced" if plan["active_scale"] < 1 else ""))
            if not any(v > 0 for v in plan["validated_weights"].values()):
                r.append("no signal has passed validation: active positions are limited to the small research sleeve")
        r.append(f"drawdown from peak {dd:.1%} (de-risk at {-self.cfg['limits']['derisk_drawdown']:.0%}, hard limit {-self.cfg['limits']['max_drawdown']:.0%})")
        return r

    def _summary(self, D, nav, halts, decisions, orders, fills, plan, mon) -> str:
        if halts:
            return f"{D}: trading halted — " + "; ".join(halts) + ". Portfolio valued at the close; no new orders."
        acted = [d for d in decisions if d["action"] in ("BUY", "INCREASE", "REDUCE", "SELL")]
        mk = (mon.get("headlines") or ["markets: no unusual moves against their own volatility"])[0]
        s = f"{D}: {mk}. "
        s += f"{len(fills)} fills executed from earlier decisions. " if fills else ""
        s += (f"Decided {len(acted)} trades for the next open: " + "; ".join(f"{d['action'].lower()} {d['asset']} to {d['target_weight']:.1%}" for d in acted[:5]) + ". ") if acted else "No trades: positions within their bands or not worth the cost. "
        nval = sum(1 for v in plan["validated_weights"].values() if v > 0)
        s += f"{nval} validated signal(s); active tilts {'from the research sleeve only' if nval == 0 else 'from validated evidence and the research sleeve'}."
        return s

    def _save(self):
        write_json_atomic(self.state_path, clean(self.state))
        write_json_atomic(self.hist_path, clean(self.hist))
