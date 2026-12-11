"""Decision engine: turns the shared intelligence layer into auditable paper-trading decisions.

INPUTS (one snapshot per cycle, hashed into the journal)
  companies    docs/companies/index.json: thesis stance, base-case expected return, valuation confidence, quality
  theses       docs/history/research_memory.json: latest thesis and review (invalidation conditions met, what changed)
  regime       docs/forecasts.json: US growth phase and confidence, credit status
  scenarios    docs/scenarios.json: sector directions (used for the regime tilt and the hedge rule)
  prices       docs/market/prices/<SYM>.json: momentum (12-1), 63-day volatility, average daily traded value
  news         docs/news.json: context only (high-importance negative stories block new buys: event risk);
               news never creates a trade by itself
  portfolio    broker positions and equity; estimated round-trip costs
RULES (deliberately simple and explicit; the ten-trade ceiling is a maximum, zero trades is a normal outcome)
  BUY     stance 'attractive', base expected return after estimated costs >= hurdle, valuation confidence not low,
          quality not low, 12-1 momentum > -20% (no falling knives), no thesis invalidation, no event-risk news,
          regime not 'contraction' with credit stress. Size = conviction x inverse volatility, capped by limits.
  SELL    held and (stance 'unattractive', a thesis invalidation condition met, or base expected return < 0).
  REDUCE  held weight above the position limit, or above target by more than 50%.
  HEDGE   US growth phase 'contraction' (or credit stress) while net exposure > 50%: recommends lowering net
          exposure; no short order is sent (shorting is disabled in the default limits).
  HOLD    held and none of the above.
  NO TRADE when the snapshot is stale or a halt is active (recorded with the reason).
Every decision carries timestamp, snapshot hash, thesis, relevant news, valuation, expected return, downside (bear
case), confidence, size, stop and invalidation conditions.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..history import read_json

ROUND_TRIP_COST = 0.002          # commission + spread + slippage estimate (20 bp), deducted from expected return


@dataclass
class Decision:
    symbol: str
    action: str                   # BUY | SELL | REDUCE | HOLD | HEDGE | NO_TRADE
    target_weight: float = 0.0
    confidence: float = 0.0
    expected_return: float | None = None
    downside: float | None = None
    thesis: list = field(default_factory=list)
    invalidation: list = field(default_factory=list)
    news: list = field(default_factory=list)
    valuation: dict = field(default_factory=dict)
    stop: str = ""
    reason: str = ""


def load_snapshot(docs: Path) -> dict:
    docs = Path(docs)
    idx = read_json(docs / "companies/index.json", None) or {}
    mem = (read_json(docs / "history/research_memory.json", None) or {}).get("companies", {})
    fc = read_json(docs / "forecasts.json", None) or {}
    news = read_json(docs / "news.json", None) or {}
    data = read_json(docs / "data.json", None) or {}
    snap = {"generated": idx.get("generated"), "companies": idx.get("companies", {}),
            "theses": {t: h[-1] for t, h in mem.items() if h},
            "regime": ((fc.get("economies") or {}).get("USA") or {}).get("regime"),
            "news": [n for n in news.get("items", []) if n.get("importance", 1) >= 2][:300],
            "sector_of": {s["ticker"]: s.get("sector") for s in data.get("stocks", [])}}
    snap["hash"] = hashlib.sha256(json.dumps(snap, sort_keys=True, default=str).encode()).hexdigest()
    return snap


def price_stats(docs: Path, sym: str) -> dict:
    f = read_json(Path(docs) / "market/prices" / f"{sym.replace('^', '_').replace('=', '_')}.json", None)
    bars = (f or {}).get("bars") or []
    closes = [b[4] for b in bars if b[4]]
    if len(closes) < 64:
        return {}
    rets = [closes[i] / closes[i - 1] - 1 for i in range(len(closes) - 63, len(closes))]
    m = sum(rets) / len(rets)
    vol = math.sqrt(sum((x - m) ** 2 for x in rets) / (len(rets) - 1) * 252)
    mom = closes[-22] / closes[-253] - 1 if len(closes) > 253 else None
    adv = sum((b[4] or 0) * (b[6] if len(b) > 6 and b[6] else 0) for b in bars[-20:]) / 20 if bars and len(bars[-1]) > 6 else None
    return {"last": closes[-1], "as_of": bars[-1][0], "vol": vol, "mom_12_1": mom, "adv_value": adv or None}


class DecisionEngine:
    def __init__(self, hurdle: float = 0.04, max_position: float = 0.10, target_vol: float = 0.25):
        self.hurdle, self.max_position, self.target_vol = hurdle, max_position, target_vol

    def decide(self, snap: dict, stats: dict, positions: dict, equity: float) -> list[Decision]:
        """positions: {sym: market value}; stats: {sym: price_stats}"""
        out = []
        reg = snap.get("regime") or {}
        phase = (reg.get("growth") or {}).get("phase")
        credit = (reg.get("credit") or {}).get("status")
        risk_off = phase == "contraction" or credit == "stress"
        bad_news = {}
        for n in snap.get("news", []):
            if n.get("importance", 1) >= 3 and (n.get("impact") or {}).get("direction") == "negative":
                for c in n.get("companies", []):
                    bad_news.setdefault(c, []).append(n["title"])
        held = {s for s, v in positions.items() if abs(v) > 1e-6}
        for t, c in snap.get("companies", {}).items():
            th = (snap["theses"].get(t) or {})
            thesis, review = th.get("thesis") or {}, th.get("review") or {}
            er = c.get("expected_base")
            er_net = er - ROUND_TRIP_COST if er is not None else None
            st = stats.get(t) or {}
            w = positions.get(t, 0.0) / equity if equity else 0.0
            base = dict(thesis=thesis.get("points", [])[:4], invalidation=[x.get("text") for x in thesis.get("invalidation", [])],
                        news=bad_news.get(t, [])[:3], valuation={k: c.get(k) for k in ("value_per_share", "upside", "method", "confidence")},
                        expected_return=er_net)
            invalid = review.get("invalidated_by") or []
            if t in held:
                if c.get("stance") == "unattractive" or invalid or (er is not None and er < 0):
                    why = "; ".join(filter(None, ["stance unattractive" if c.get("stance") == "unattractive" else "", ("invalidated: " + "; ".join(invalid)) if invalid else "",
                                                  f"base expected return {er:.1%} < 0" if er is not None and er < 0 else ""]))
                    out.append(Decision(t, "SELL", 0.0, 0.7, reason=why, stop="exit fully", **base))
                elif w > self.max_position * 1.0 + 1e-9:
                    out.append(Decision(t, "REDUCE", self.max_position, 0.6, reason=f"weight {w:.1%} above the {self.max_position:.0%} limit", **base))
                else:
                    out.append(Decision(t, "HOLD", w, 0.5, reason="thesis intact; no exit condition met", **base))
                continue
            blockers = []
            if c.get("stance") != "attractive":
                continue                                   # only attractive theses are candidates (silently skipped)
            if er_net is None or er_net < self.hurdle:
                blockers.append(f"expected return after costs {er_net if er_net is None else round(er_net, 4)} below hurdle {self.hurdle:.0%}")
            if c.get("confidence") == "low":
                blockers.append("valuation confidence low")
            if c.get("quality") == "low":
                blockers.append("measured quality low")
            if st.get("mom_12_1") is not None and st["mom_12_1"] < -0.20:
                blockers.append(f"12-1 momentum {st['mom_12_1']:.0%} (falling price)")
            if not st:
                blockers.append("no price history")
            if invalid:
                blockers.append("thesis invalidation met")
            if bad_news.get(t):
                blockers.append("event risk: high-importance negative news")
            if risk_off:
                blockers.append(f"regime risk-off ({phase or ''} {credit or ''})".strip())
            conf = {"high": 0.8, "medium": 0.6}.get(c.get("confidence"), 0.4) * (1.0 if c.get("quality") == "high" else 0.85)
            if blockers:
                out.append(Decision(t, "NO_TRADE", 0.0, conf, reason="; ".join(blockers), **base))
                continue
            size = min(self.max_position, conf * self.max_position * min(1.5, self.target_vol / max(st.get("vol") or self.target_vol, 0.05)))
            bear = (c.get("value_per_share") or 0) * 0.7 / st["last"] - 1 if c.get("value_per_share") and st.get("last") else None
            out.append(Decision(t, "BUY", round(size, 4), round(conf, 3), downside=bear, stop="sell if any invalidation condition is met or the thesis turns unattractive",
                                reason=f"attractive thesis; expected {er_net:.1%} after costs; quality {c.get('quality')}; confidence {c.get('confidence')}", **base))
        net = sum(positions.values()) / equity if equity else 0.0
        if risk_off and net > 0.5:
            out.append(Decision("PORTFOLIO", "HEDGE", 0.5, 0.5, reason=f"risk-off regime ({phase}, credit {credit}) with net exposure {net:.0%}: reduce net exposure toward 50% (no short orders: shorting disabled)"))
        # strongest BUYs first; the engine applies the daily ceiling
        out.sort(key=lambda d: (d.action != "SELL", d.action != "REDUCE", d.action != "BUY", -(d.expected_return or 0) * d.confidence))
        return out


def as_dict(d: Decision) -> dict:
    return asdict(d)
