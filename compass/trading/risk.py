"""Pre-trade risk controls for the paper-trading engine. Every proposed order passes `RiskManager.check`; a failed
check is recorded with its reasons and nothing is sent. Controls apply to buys and sells alike, except that
risk-reducing sells are always allowed through the exposure limits (they never increase risk).

State files (in the runner's state directory, never in the repository): KILL (kill switch: no new orders and all open
orders cancelled), PAUSE (manual pause: no new orders). Deleting the file is the only way to resume.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class RiskLimits:
    max_gross_exposure: float = 1.0        # gross / equity (1.0 = fully invested, no leverage)
    max_net_exposure: float = 1.0
    max_leverage: float = 1.0
    max_position: float = 0.10             # single name / equity
    max_sector: float = 0.30
    max_currency_non_base: float = 0.50
    max_daily_loss: float = 0.02           # vs start-of-day equity
    max_drawdown: float = 0.15             # vs equity peak
    max_trades_per_day: int = 10           # a ceiling, not a target
    max_order_adv_share: float = 0.01      # order value / average daily traded value
    min_expected_return_after_costs: float = 0.04   # annualised, base case
    max_quote_age_minutes: float = 30.0
    max_data_age_days: float = 3.0         # intelligence snapshot (valuations, theses) freshness


class RiskManager:
    def __init__(self, limits: RiskLimits | None = None, state_dir: Path | None = None):
        self.L = limits or RiskLimits()
        self.dir = Path(state_dir) if state_dir else None

    # -------------------------------------------------- switches
    def _flag(self, name: str) -> bool:
        return bool(self.dir and (self.dir / name).exists())

    def kill_switch(self) -> bool:
        return self._flag("KILL")

    def paused(self) -> bool:
        return self._flag("PAUSE")

    def set_flag(self, name: str, on: bool, note: str = "") -> None:
        p = self.dir / name
        if on:
            p.write_text(f"{datetime.now(timezone.utc).isoformat()} {note}\n", encoding="utf-8")
        elif p.exists():
            p.unlink()

    # -------------------------------------------------- portfolio-level halts
    def halt_reasons(self, equity: float, day_start_equity: float, peak_equity: float, data_age_days: float | None, connected: bool) -> list[str]:
        r = []
        if self.kill_switch():
            r.append("kill switch is on")
        if self.paused():
            r.append("manually paused")
        if not connected:
            r.append("broker disconnected")
        if day_start_equity and equity / day_start_equity - 1 < -self.L.max_daily_loss:
            r.append(f"daily loss {equity / day_start_equity - 1:.2%} beyond -{self.L.max_daily_loss:.0%}")
        if peak_equity and equity / peak_equity - 1 < -self.L.max_drawdown:
            r.append(f"drawdown {equity / peak_equity - 1:.2%} beyond -{self.L.max_drawdown:.0%}")
        if data_age_days is None or data_age_days > self.L.max_data_age_days:
            r.append(f"intelligence snapshot stale ({'unknown age' if data_age_days is None else f'{data_age_days:.1f} days'}; limit {self.L.max_data_age_days})")
        return r

    # -------------------------------------------------- order-level checks
    def check(self, order, ctx: dict) -> list[str]:
        """ctx: equity, positions {sym: value}, sector_of {sym: s}, currency_of {sym: c}, base, price, quote_age_min, adv_value,
        trades_today, keys_today, expected_return, est_cost_pct, sector."""
        L, r = self.L, []
        eq = ctx["equity"]
        val = order.quantity * ctx["price"]
        sgn = 1 if order.side == "BUY" else -1
        pos = dict(ctx["positions"])
        cur = pos.get(order.symbol, 0.0)
        new = cur + sgn * val
        reducing = abs(new) < abs(cur) - 1e-9
        if order.key in ctx.get("keys_today", set()):
            r.append(f"duplicate order (key {order.key} already used today)")
        if ctx.get("trades_today", 0) >= L.max_trades_per_day:
            r.append(f"daily trade limit {L.max_trades_per_day} reached")
        qa = ctx.get("quote_age_min")
        if qa is None or qa > L.max_quote_age_minutes:
            r.append(f"stale or missing price ({'none' if qa is None else f'{qa:.0f} min old'}; limit {L.max_quote_age_minutes:.0f} min)")
        if reducing:
            return r
        pos[order.symbol] = new
        gross = sum(abs(v) for v in pos.values()) / eq
        net = sum(pos.values()) / eq
        if abs(new) / eq > L.max_position + 1e-9:
            r.append(f"position {abs(new) / eq:.1%} > max {L.max_position:.0%}")
        sec = ctx["sector_of"].get(order.symbol)
        if sec:
            sv = sum(abs(v) for s, v in pos.items() if ctx["sector_of"].get(s) == sec) / eq
            if sv > L.max_sector + 1e-9:
                r.append(f"sector {sec} {sv:.1%} > max {L.max_sector:.0%}")
        nb = sum(abs(v) for s, v in pos.items() if ctx["currency_of"].get(s, ctx["base"]) != ctx["base"]) / eq
        if nb > L.max_currency_non_base + 1e-9:
            r.append(f"non-{ctx['base']} exposure {nb:.1%} > max {L.max_currency_non_base:.0%}")
        if gross > min(L.max_gross_exposure, L.max_leverage) + 1e-9:
            r.append(f"gross exposure {gross:.2f}x > max {min(L.max_gross_exposure, L.max_leverage):.2f}x")
        if abs(net) > L.max_net_exposure + 1e-9:
            r.append(f"net exposure {net:.2f}x > max {L.max_net_exposure:.2f}x")
        adv = ctx.get("adv_value")
        if not adv:
            r.append("liquidity unknown (no average daily traded value)")
        elif val / adv > L.max_order_adv_share:
            r.append(f"order is {val / adv:.2%} of average daily traded value (> {L.max_order_adv_share:.0%})")
        er, cost = ctx.get("expected_return"), ctx.get("est_cost_pct", 0.0)
        if order.side == "BUY" and (er is None or er - cost < L.min_expected_return_after_costs):
            shown = "n/a" if er is None else f"{er - cost:.1%}"
            r.append(f"expected return after costs {shown} < {L.min_expected_return_after_costs:.0%}")
        return r

    def describe(self) -> dict:
        return asdict(self.L)
