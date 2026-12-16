"""Approval desk: Macro Compass proposes, a human approves, IBKR PAPER executes, the desk reconciles.

python -m compass.trading.desk sync
python -m compass.trading.desk propose
python -m compass.trading.desk approve <id> | reject <id> [--note ...]
python -m compass.trading.desk submit
python -m compass.trading.desk monitor
python -m compass.trading.desk loop [--every 600]
python -m compass.trading.desk status | kill | resume

IBKR is authoritative for balances, positions, orders and fills.
Every order requires human approval. PAPER only.
Proposals expire and are revalidated before submission.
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

PROPOSAL_TTL_MIN = 120
MAX_DRIFT = 0.02
MIN_TRADE_W = 0.01
VERSION = "desk-1.0.0"


def load_local_desk_environment(path: Path | None = None, environ=None) -> None:
    """Load local credentials without logging secrets."""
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
            if (
                len(value) >= 2
                and value[0] == value[-1]
                and value[0] in "\"'"
            ):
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
        raise RuntimeError(
            "Desk service-token client ID configuration does not match"
        )


def utc(dt: datetime | None = None) -> str:
    return (
        dt or datetime.now(timezone.utc)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")


def quote_age_minutes(asof: str | None, now: datetime) -> float | None:
    if not asof:
        return None

    try:
        t = datetime.fromisoformat(asof.replace("Z", "+00:00"))

        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)

        age = (
            now.astimezone(timezone.utc)
            - t.astimezone(timezone.utc)
        ).total_seconds() / 60

        return age if age >= 0 else None

    except (ValueError, TypeError):
        return None


def _valid_positive(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def _valid_quote(quote) -> bool:
    return (
        isinstance(quote, (tuple, list))
        and len(quote) >= 2
        and _valid_positive(quote[0])
        and isinstance(quote[1], str)
        and bool(quote[1])
    )


def _available_buying_power(account: dict) -> float | None:
    bp = account.get("buying_power")

    if (
        isinstance(bp, (int, float))
        and not isinstance(bp, bool)
        and math.isfinite(bp)
        and bp >= 0
    ):
        return float(bp)

    cash = account.get("cash")

    if (
        isinstance(cash, (int, float))
        and not isinstance(cash, bool)
        and math.isfinite(cash)
        and cash >= 0
    ):
        return float(cash)

    return None


class Desk:

    def __init__(
        self,
        broker: Broker,
        docs: Path,
        state: Path,
        limits: RiskLimits | None = None,
        clock=None,
    ):
        self.b = broker
        self.docs = Path(docs)
        self.dir = Path(state)

        self.dir.mkdir(parents=True, exist_ok=True)

        self.j = Journal(self.dir / "desk_journal.jsonl")
        self.learning = DecisionLearning(self.dir / "learning.jsonl")
        self.risk = RiskManager(limits or RiskLimits(), self.dir)

        self.clock = clock or (
            lambda: datetime.now(timezone.utc)
        )

    # ---------------------------------------------------------------
    # Broker state
    # ---------------------------------------------------------------

    def sync(self) -> dict:
        if not self.b.connected():
            self.b.connect()

        acct = self.b.account()

        if acct.get("mode") not in ("paper", "simulated"):
            raise RuntimeError("desk refuses non-paper accounts")

        pos = {
            s: {
                "quantity": p.quantity,
                "avg_cost": p.avg_cost,
                "currency": p.currency,
            }
            for s, p in self.b.positions().items()
        }

        prices = {}

        for s in pos:
            px = self.b.price(s)

            if px:
                prices[s] = {
                    "price": px[0],
                    "as_of": px[1],
                }

        eq = acct.get("equity") or 0.0

        for s, p in pos.items():
            v = p["quantity"] * (
                prices.get(s, {}).get("price") or p["avg_cost"]
            )

            p.update(
                value=v,
                weight=v / eq if eq else None,
                price=prices.get(s, {}).get("price"),
                price_as_of=prices.get(s, {}).get("as_of"),
            )

        snap = {
            "at": utc(self.clock()),
            "account": {
                k: acct.get(k)
                for k in (
                    "mode",
                    "cash",
                    "equity",
                    "market_value",
                    "buying_power",
                    "available_funds",
                    "currency",
                )
            },
            "account_id_masked": (
                str(acct.get("account", ""))[:2] + "***"
                if acct.get("account") else None
            ),
            "positions": pos,
            "open_orders": [
                o.__dict__ for o in self.b.open_orders()
            ],
            "fills": [
                f.__dict__ for f in self.b.fills()
            ][-200:],
            "source": f"{self.b.name} ({acct.get('mode')})",
        }

        self.j.append(
            "sync",
            {
                "equity": snap["account"]["equity"],
                "cash": snap["account"]["cash"],
                "positions": len(pos),
            },
        )

        snap["portfolio_analysis"] = self._portfolio_analysis(snap)

        self.learning.account_mark(
            float(snap["account"].get("equity") or 0),
            self.clock(),
        )

        (self.dir / "broker_snapshot.json").write_text(
            json.dumps(snap, indent=1, default=str)
        )

        return snap

    def _portfolio_analysis(self, snap: dict) -> dict:
        """Analyze actual broker holdings using the strategic universe."""
        from ..autopilot.config import UNIVERSE

        sectors = {}

        try:
            data = json.loads(
                (self.docs / "data.json").read_text(encoding="utf-8")
            )

            sectors.update({
                x.get("ticker"): x.get("sector")
                for x in data.get("stocks", [])
                if x.get("ticker")
            })

        except (OSError, ValueError):
            pass

        try:
            master = json.loads(
                (
                    self.docs / "universe/security_master.json"
                ).read_text(encoding="utf-8")
            )

            sectors.update({
                x.get("ticker"): x.get("sector")
                for x in master.get("securities", [])
                if x.get("ticker") and x.get("sector")
            })

        except (OSError, ValueError):
            pass

        eq = float(snap["account"].get("equity") or 0)

        groups = {}
        etfs = {}

        gross = sum(
            abs(float(p.get("value") or 0))
            for p in snap["positions"].values()
        )

        for sym, p in snap["positions"].items():
            meta = UNIVERSE.get(sym)

            sleeve = meta[0] if meta else "other"

            sector = (
                (meta[3] if meta else None)
                or p.get("sector")
                or sectors.get(sym)
                or "unclassified"
            )

            groups[sector] = (
                groups.get(sector, 0.0)
                + float(p.get("value") or 0)
            )

            if meta:
                etfs[sym] = {
                    "value": p.get("value"),
                    "weight": p.get("weight"),
                    "sleeve": sleeve,
                    "region": meta[1],
                    "currency_exposure": meta[2],
                }

        pending_value = 0.0
        unpriced_open_orders = 0

        for o in snap["open_orders"]:
            price = o.get("limit_price")
            qty = o.get("quantity")

            if not _valid_positive(price) or not _valid_positive(qty):
                unpriced_open_orders += 1
                continue

            value = abs(float(qty) * float(price))

            pending_value += value
            gross += value

            meta = UNIVERSE.get(o.get("symbol"))

            sector = (
                (meta[3] if meta else None)
                or sectors.get(o.get("symbol"))
                or "unclassified"
            )

            groups[sector] = groups.get(sector, 0.0) + value

        return {
            "strategic_instruments_supported": len(UNIVERSE),
            "held_etfs": etfs,
            "sector_weights": (
                {k: v / eq for k, v in groups.items()}
                if eq and not unpriced_open_orders else {}
            ),
            "gross_exposure_including_open_orders": (
                gross / eq if eq and not unpriced_open_orders else None
            ),
            "open_order_notional": (
                pending_value if not unpriced_open_orders else None
            ),
            "unpriced_open_orders": unpriced_open_orders,
            "cash_weight": (
                (snap["account"].get("cash") or 0) / eq if eq else None
            ),
            "buying_power": snap["account"].get("buying_power"),
            "open_orders": len(snap["open_orders"]),
        }

    # ---------------------------------------------------------------
    # Proposal journal
    # ---------------------------------------------------------------

    def proposals(self) -> dict:
        """Return latest status of every proposal from the journal."""
        out = {}

        for r in self.j.records():
            d = r["data"]

            if r["kind"] == "proposal":
                out[d["id"]] = dict(
                    d,
                    status="proposed",
                    history=[
                        {
                            "at": r["ts"],
                            "status": "proposed",
                        }
                    ],
                )

            elif (
                r["kind"] in (
                    "approve",
                    "reject",
                    "expire",
                    "submit",
                    "submit_refused",
                    "order_status",
                    "fill",
                    "reconcile",
                )
                and d.get("id") in out
            ):
                p = out[d["id"]]

                st = {
                    "approve": "approved",
                    "reject": "rejected",
                    "expire": "expired",
                    "submit": "submitted",
                    "submit_refused": "refused at submission",
                    "order_status": d.get("status"),
                    "fill": (
                        "filled"
                        if d.get("complete")
                        else "partially filled"
                    ),
                    "reconcile": "reconciled",
                }[r["kind"]]

                p["status"] = st

                p["history"].append({
                    "at": r["ts"],
                    "status": st,
                    **{
                        k: v for k, v in d.items()
                        if k not in ("id",)
                    },
                })

        return out

    # ---------------------------------------------------------------
    # Proposals
    # ---------------------------------------------------------------

    def propose(
        self,
        intel: dict | None = None,
        reason: str = "scheduled review",
    ) -> dict:
        """Generate proposals only when portfolio and trade risk checks pass."""
        from .. import selection as SEL

        snap = self.sync()
        eq = snap["account"].get("equity")

        if not _valid_positive(eq):
            summary = {
                "at": snap["at"],
                "reason": reason,
                "proposals": 0,
                "approvable": 0,
                "decision": (
                    "NO ACTION: account equity is missing or invalid"
                ),
                "open_orders": len(snap["open_orders"]),
            }

            self.j.append("proposal_run", summary)

            return {
                "summary": summary,
                "proposals": [],
            }

        cur = {
            s: p["weight"] or 0.0
            for s, p in snap["positions"].items()
        }

        R = SEL.rank(self.docs)

        con = SEL.construct(
            R,
            held=cur,
            max_position=self.risk.L.max_position,
            max_sector=getattr(self.risk.L, "max_sector", 0.30),
        )

        rows = con["rows"]
        tgt = con["target"]

        allocation_risk = con.get("risk", {})

        allocation_eligible = (
            allocation_risk.get("allocation_eligible") is True
        )

        allocation_failure = (
            "portfolio allocation failed risk eligibility: "
            f"individual={allocation_risk.get('individual_breaches')}, "
            f"sector={allocation_risk.get('sector_breaches')}, "
            f"unclassified={allocation_risk.get('unclassified_exposure')}"
        )

        open_ids = {
            p["id"]
            for p in self.proposals().values()
            if p["status"] in (
                "proposed",
                "approved",
                "submitted",
                "partially filled",
            )
        }

        for pid in list(open_ids):
            self.j.append(
                "expire",
                {
                    "id": pid,
                    "reason": "superseded by a new proposal set",
                },
            )

        made = []
        trades_today = self._trades_today()
        invalid_prices = 0

        open_symbols = {
            o.get("symbol")
            for o in snap["open_orders"]
        }

        blocked_by_open = []

        mats = [
            e
            for e in (intel or {}).get("events", [])
            if e.get("materiality") in ("critical", "high")
        ]

        for s in sorted(
            set(cur) | set(tgt),
            key=lambda sym: -abs(
                tgt.get(sym, 0) - cur.get(sym, 0)
            ),
        ):
            d = tgt.get(s, 0.0) - cur.get(s, 0.0)

            if abs(d) < MIN_TRADE_W:
                continue

            if s in open_symbols:
                blocked_by_open.append(s)
                continue

            r = rows.get(s) or {}

            broker_quote = self.b.price(s)
            held_quote = snap["positions"].get(s) or {}

            if _valid_quote(broker_quote):
                px, quote_time = (
                    float(broker_quote[0]),
                    broker_quote[1],
                )

            elif (
                _valid_positive(held_quote.get("price"))
                and held_quote.get("price_as_of")
            ):
                px = float(held_quote["price"])
                quote_time = held_quote["price_as_of"]

            else:
                invalid_prices += 1
                continue

            qty = math.floor(abs(d) * eq / px)

            if qty < 1:
                continue

            side = "BUY" if d > 0 else "SELL"

            if side == "SELL":
                qty = min(
                    qty,
                    int(
                        snap["positions"].get(s, {}).get(
                            "quantity", 0
                        )
                    ),
                )

                if qty < 1:
                    continue

            action = (
                "INITIATE" if s not in cur
                else "CLOSE" if s not in tgt
                else "INCREASE" if d > 0
                else "REDUCE"
            )

            limit_price = round(
                px * (1.005 if side == "BUY" else 0.995),
                2,
            )

            if not _valid_positive(limit_price):
                invalid_prices += 1
                continue

            o = Order(
                s,
                side,
                float(qty),
                "LMT",
                limit_price,
            )

            qage = quote_age_minutes(
                quote_time,
                self.clock(),
            )

            ctx = self._ctx(
                snap,
                rows,
                s,
                px,
                qty,
                trades_today + len(made),
                qage,
            )

            pid = "P" + hashlib.sha256(
                f"{s}{side}{qty}{snap['at']}".encode()
            ).hexdigest()[:10]

            o.key = pid

            checks = self.risk.check(o, ctx)

            # Fail closed when the complete portfolio is not eligible.
            if not allocation_eligible:
                checks.append(allocation_failure)

            if any(
                not _valid_positive(x.get("limit_price"))
                or not _valid_positive(x.get("quantity"))
                for x in snap["open_orders"]
            ):
                checks.append(
                    "existing open order exposure is unknown"
                )

            if side == "BUY":
                available = _available_buying_power(
                    snap["account"]
                )

                if (
                    available is None
                    or qty * limit_price > available
                ):
                    checks.append(
                        "insufficient or unknown buying power"
                    )

            ev = [
                e for e in mats
                if s in e.get("tickers", [])
            ]

            prop = {
                "id": pid,
                "key": pid,
                "created": snap["at"],
                "expires": utc(
                    self.clock()
                    + timedelta(minutes=PROPOSAL_TTL_MIN)
                ),
                "action": action,
                "symbol": s,
                "side": side,
                "quantity": qty,
                "order_type": "LMT",
                "limit_price": o.limit_price,
                "reference_price": px,
                "weight_now": cur.get(s, 0.0),
                "weight_target": tgt.get(s, 0.0),
                "value": qty * px,
                "trigger": reason,
                "rationale": con["notes"].get(s, ""),
                "evidence": {
                    "rank": r.get("rank"),
                    "score": r.get("score"),
                    "components": r.get("components"),
                    "value_per_share": r.get("value"),
                    "bear": r.get("bear"),
                    "bull": r.get("bull"),
                    "valuation_date": r.get("valuation_date"),
                    "expected_returns": {
                        "base": r.get("er_base"),
                        "bear": r.get("er_bear"),
                    },
                    "confidence": r.get("confidence_label"),
                    "thesis": r.get("thesis"),
                    "sector": r.get("sector"),
                    "events": [
                        {
                            "headline": e["headline"],
                            "materiality": e["materiality"],
                            "evidence": e["evidence"],
                            "sources": len(e["sources"]),
                        }
                        for e in ev
                    ][:3],
                },
                "expected_return": r.get("er_base"),
                "downside": r.get("er_bear"),
                "confidence": r.get("confidence_label"),
                "risks": [
                    (
                        f"worst macro stress "
                        f"{r['worst_stress']:+.1%}"
                        if r.get("worst_stress") is not None
                        else None
                    ),
                    r.get("implied"),
                ],
                "portfolio_impact": {
                    "weight": [
                        cur.get(s, 0.0),
                        tgt.get(s, 0.0),
                    ],
                    "cash_after": (
                        snap["account"].get("cash") or 0
                    ) - (
                        1 if side == "BUY" else -1
                    ) * qty * px,
                    "portfolio_risk": allocation_risk,
                },
                "risk_checks": checks or ["passed"],
                "eligible_for_approval": not checks,
                "model": {
                    "selection": SEL.SCORE_VERSION,
                    "desk": VERSION,
                },
                "uncertainty": (
                    "valuation model conservative vs market "
                    "(ranking uses percentiles); expected return "
                    "is the convergence case, not a forecast"
                ),
            }

            prop["risks"] = [
                x for x in prop["risks"] if x
            ]

            self.j.append("proposal", prop)

            regime = None
            data_path = self.docs / "data.json"

            if data_path.exists():
                try:
                    regime = json.loads(
                        data_path.read_text(encoding="utf-8")
                    ).get("regime")

                except (OSError, ValueError):
                    regime = None

            self.learning.thesis(prop, regime)
            made.append(prop)

        summary = {
            "at": snap["at"],
            "reason": reason,
            "proposals": len(made),
            "approvable": sum(
                p["eligible_for_approval"] for p in made
            ),
            "decision": (
                "NO ACTION: holdings are within their bands "
                "of the target, or changes are not worth trading"
                if not made
                else "trades proposed for approval"
            ),
            "portfolio_risk_target": allocation_risk,
            "allocation_eligible": allocation_eligible,
            "stress_target": con.get("stress"),
            "coverage": R.get("coverage"),
            "open_orders": len(snap["open_orders"]),
            "prices_rejected": invalid_prices,
            "cash": snap["account"].get("cash"),
            "buying_power": snap["account"].get("buying_power"),
            "symbols_held_by_open_orders": sorted(
                set(blocked_by_open)
            ),
        }

        self.j.append("proposal_run", summary)

        return {
            "summary": summary,
            "proposals": made,
        }

    def _trades_today(self) -> int:
        d = utc(self.clock())[:10]

        return sum(
            1
            for r in self.j.records("submit")
            if r["ts"][:10] == d
        )

    def _ctx(
        self,
        snap,
        rows,
        s,
        px,
        quantity,
        trades_today,
        quote_age_min,
    ):
        eq = snap["account"]["equity"] or 1.0
        r = rows.get(s) or {}

        from .broker import ib_commission

        notional = max(
            float(quantity) * float(px),
            1e-9,
        )

        estimated_cost = (
            0.005 + ib_commission(quantity, px) / notional
        )

        effective_positions = {
            k: float(v["value"] or 0)
            for k, v in snap["positions"].items()
        }

        for pending in snap["open_orders"]:
            sym = pending.get("symbol")
            px_pending = pending.get("limit_price")

            if (
                sym
                and _valid_positive(px_pending)
                and _valid_positive(pending.get("quantity"))
            ):
                signed = (
                    1 if pending.get("side") == "BUY" else -1
                )

                effective_positions[sym] = (
                    effective_positions.get(sym, 0.0)
                    + signed
                    * float(pending.get("quantity") or 0)
                    * float(px_pending)
                )

        return {
            "equity": eq,
            "positions": effective_positions,
            "sector_of": {
                k: (rows.get(k) or {}).get("archetype")
                for k in set(effective_positions) | {s}
            },
            "currency_of": {
                k: (
                    (rows.get(k) or {}).get("currency_exposure")
                    or v.get("currency", "USD")
                )
                for k, v in snap["positions"].items()
            } | {
                s: r.get("currency_exposure") or "USD"
            },
            "base": snap["account"].get("currency") or "USD",
            "price": px,
            "quote_age_min": quote_age_min,
            "adv_value": r.get("adv"),
            "trades_today": trades_today,
            "keys_today": set(),
            "expected_return": r.get("er_base"),
            "est_cost_pct": estimated_cost,
        }

    # ---------------------------------------------------------------
    # Human decision
    # ---------------------------------------------------------------

    def decide(
        self,
        pid: str,
        approve: bool,
        note: str = "",
        by: str = "owner (CLI)",
    ) -> dict:
        """Record a human decision; ineligible proposals cannot be approved."""
        p = self.proposals().get(pid)

        if not p:
            raise KeyError(pid)

        if p["status"] != "proposed":
            raise ValueError(
                f"{pid} is {p['status']}; only 'proposed' can be decided"
            )

        if approve and not p.get("eligible_for_approval", False):
            raise ValueError(
                f"{pid} failed risk checks: {p.get('risk_checks')}"
            )

        if approve:
            portfolio_risk = (
                (p.get("portfolio_impact") or {}).get(
                    "portfolio_risk"
                ) or {}
            )

            if portfolio_risk.get("allocation_eligible") is not True:
                raise ValueError(
                    f"{pid} cannot be approved: portfolio allocation "
                    "is not risk-eligible"
                )

        if approve and (
            p.get("order_type") != "LMT"
            or not _valid_positive(p.get("limit_price"))
            or not _valid_positive(p.get("reference_price"))
            or not _valid_positive(p.get("quantity"))
        ):
            raise ValueError(
                f"{pid} has invalid execution price or quantity"
            )

        self.j.append(
            "approve" if approve else "reject",
            {
                "id": pid,
                "note": note,
                "by": by,
            },
        )

        self.learning.decision(
            pid,
            "approve" if approve else "reject",
            note,
            by,
        )

        return self.proposals()[pid]

    # ---------------------------------------------------------------
    # Execution
    # ---------------------------------------------------------------

    def submit(self) -> list[dict]:
        """Submit approved proposals only after fresh portfolio risk checks."""
        out = []

        if self.risk.kill_switch() or self.risk.paused():
            return [
                {
                    "refused": (
                        "kill switch or pause is on: nothing sent"
                    )
                }
            ]

        proposals = [
            p for p in self.proposals().values()
            if p["status"] == "approved"
        ]

        if not proposals:
            return out

        snap = self.sync()

        broker_keys = (
            {o.get("key") for o in snap["open_orders"]}
            | {
                self._key_of(f)
                for f in snap["fills"]
            }
        )

        now = self.clock()

        unknown_open_orders = any(
            not _valid_positive(o.get("limit_price"))
            or not _valid_positive(o.get("quantity"))
            for o in snap["open_orders"]
        )

        # Recompute allocation using current broker holdings.
        # Never rely only on the allocation that existed when approved.
        rows = None
        allocation_eligible = False

        allocation_failure = (
            "current portfolio allocation is unavailable"
        )

        try:
            from .. import selection as SEL

            R = SEL.rank(self.docs)

            held = {
                s: (p.get("weight") or 0.0)
                for s, p in snap["positions"].items()
            }

            current_allocation = SEL.construct(
                R,
                held=held,
                max_position=self.risk.L.max_position,
                max_sector=getattr(
                    self.risk.L,
                    "max_sector",
                    0.30,
                ),
            )

            rows = current_allocation["rows"]

            current_risk = current_allocation.get("risk", {})

            allocation_eligible = (
                current_risk.get("allocation_eligible") is True
            )

            if not allocation_eligible:
                allocation_failure = (
                    "current portfolio allocation failed risk eligibility: "
                    f"individual={current_risk.get('individual_breaches')}, "
                    f"sector={current_risk.get('sector_breaches')}, "
                    f"unclassified={current_risk.get('unclassified_exposure')}"
                )

        except Exception as exc:
            rows = None
            allocation_eligible = False

            allocation_failure = (
                "current portfolio risk inputs unavailable: "
                f"{type(exc).__name__}: {exc}"
            )

        today_keys = {
            r["data"].get("id")
            for r in self.j.records("submit")
            if r["ts"][:10] == utc(now)[:10]
        }

        for p in proposals:
            why = []

            approvals = [
                h
                for h in p.get("history", [])
                if h.get("status") == "approved" and h.get("by")
            ]

            approval = approvals[-1] if approvals else None

            if not approval:
                why.append(
                    "missing explicit human approval record"
                )

            if p.get("order_type") != "LMT":
                why.append(
                    "only limit orders are permitted"
                )

            if not _valid_positive(p.get("limit_price")):
                why.append(
                    "invalid or missing limit price"
                )

            if not _valid_positive(p.get("reference_price")):
                why.append(
                    "invalid or missing proposal reference price"
                )

            if not _valid_positive(p.get("quantity")):
                why.append(
                    "invalid or missing order quantity"
                )

            if rows is None:
                why.append(
                    "current portfolio risk inputs unavailable"
                )

            if not allocation_eligible:
                why.append(allocation_failure)

            if unknown_open_orders:
                why.append(
                    "existing open order exposure is unknown"
                )

            if utc(now) > p["expires"]:
                self.j.append(
                    "expire",
                    {
                        "id": p["id"],
                        "reason": (
                            "approval came after the proposal expired"
                        ),
                    },
                )
                continue

            if (
                p["key"] in broker_keys
                or any(
                    r["data"].get("id") == p["id"]
                    for r in self.j.records("submit")
                )
            ):
                why.append(
                    "duplicate: an order for this proposal already exists"
                )

            px = self.b.price(p["symbol"])

            if not _valid_quote(px):
                why.append("no current price")
                current_price, age = None, None

            else:
                current_price = float(px[0])
                age = quote_age_minutes(px[1], now)

            if (
                age is None
                or age > self.risk.L.max_quote_age_minutes
            ):
                why.append(
                    "no current quote timestamp or quote is stale"
                )

            if (
                current_price is not None
                and _valid_positive(p.get("reference_price"))
                and abs(
                    current_price / p["reference_price"] - 1
                ) > MAX_DRIFT
            ):
                why.append(
                    f"price moved "
                    f"{current_price / p['reference_price'] - 1:+.1%} "
                    f"since the proposal (> {MAX_DRIFT:.0%}): re-propose"
                )

            if p.get("side") not in ("BUY", "SELL"):
                why.append("invalid order side")

            available = _available_buying_power(
                snap["account"]
            )

            if (
                p.get("side") == "BUY"
                and (
                    available is None
                    or not _valid_positive(p.get("quantity"))
                    or not _valid_positive(p.get("limit_price"))
                    or p["quantity"] * p["limit_price"] > available
                )
            ):
                why.append(
                    "insufficient or unknown buying power now"
                )

            o = None

            if (
                current_price is not None
                and rows is not None
                and _valid_positive(p.get("quantity"))
                and p.get("side") in ("BUY", "SELL")
            ):
                o = Order(
                    p["symbol"],
                    p["side"],
                    float(p["quantity"]),
                    "LMT",
                    p.get("limit_price"),
                    key=p.get("key", ""),
                    reason=p.get("action", ""),
                    approval_id=p.get("id"),
                    approved_by=(
                        approval.get("by") if approval else None
                    ),
                )

                ctx = self._ctx(
                    snap,
                    rows,
                    p["symbol"],
                    current_price,
                    p["quantity"],
                    self._trades_today(),
                    age,
                )

                ctx["keys_today"] = today_keys | broker_keys

                why.extend(self.risk.check(o, ctx))

            if why:
                self.j.append(
                    "submit_refused",
                    {
                        "id": p["id"],
                        "reasons": why,
                    },
                )

                out.append({
                    "id": p["id"],
                    "refused": why,
                })

                continue

            try:
                o = self.b.place(o)

            except Exception as e:
                self.j.append(
                    "submit_refused",
                    {
                        "id": p["id"],
                        "reasons": [
                            (
                                f"broker error: "
                                f"{type(e).__name__}: {e}"
                            )[:200]
                        ],
                    },
                )

                out.append({
                    "id": p["id"],
                    "refused": [str(e)[:200]],
                })

                continue

            self.j.append(
                "submit",
                {
                    "id": p["id"],
                    "order_id": o.id,
                    "status": o.status,
                    "symbol": o.symbol,
                    "side": o.side,
                    "quantity": o.quantity,
                    "limit": o.limit_price,
                },
            )

            out.append({
                "id": p["id"],
                "order_id": o.id,
                "status": o.status,
            })

        return out

    @staticmethod
    def _key_of(f: dict) -> str | None:
        return f.get("key")

    # ---------------------------------------------------------------
    # Monitoring
    # ---------------------------------------------------------------

    def monitor(self) -> dict:
        """Reconcile broker order status and fills."""
        snap = self.sync()

        subs = {
            r["data"]["order_id"]: r["data"]
            for r in self.j.records("submit")
        }

        open_ids = {
            str(o["id"])
            for o in snap["open_orders"]
        }

        logged = {
            (
                r["data"]["order_id"],
                r["data"].get("fill_time"),
            )
            for r in self.j.records("fill")
        }

        filled_qty: dict[str, float] = {}

        for f in snap["fills"]:
            if f["order_id"] in subs:
                filled_qty[f["order_id"]] = (
                    filled_qty.get(f["order_id"], 0.0)
                    + f["quantity"]
                )

                if (
                    f["order_id"],
                    f["time"],
                ) not in logged:
                    s = subs[f["order_id"]]

                    self.j.append(
                        "fill",
                        {
                            "id": s["id"],
                            "order_id": f["order_id"],
                            "quantity": f["quantity"],
                            "price": f["price"],
                            "commission": f["commission"],
                            "fill_time": f["time"],
                            "complete": (
                                filled_qty[f["order_id"]]
                                >= s["quantity"] - 1e-9
                            ),
                        },
                    )

        props = self.proposals()
        rec = []

        for oid, s in subs.items():
            p = props.get(s["id"]) or {}
            q = filled_qty.get(oid, 0.0)

            if (
                oid not in open_ids
                and q < s["quantity"] - 1e-9
                and p.get("status") not in (
                    "cancelled / unfilled",
                    "reconciled",
                )
            ):
                self.j.append(
                    "order_status",
                    {
                        "id": s["id"],
                        "order_id": oid,
                        "status": "cancelled / unfilled",
                        "filled": q,
                    },
                )

            if (
                q >= s["quantity"] - 1e-9
                and p.get("status") != "reconciled"
            ):
                held = snap["positions"].get(
                    s["symbol"], {}
                ).get("quantity", 0.0)

                self.j.append(
                    "reconcile",
                    {
                        "id": s["id"],
                        "order_id": oid,
                        "filled": q,
                        "broker_position_after": held,
                    },
                )

                rec.append({
                    "id": s["id"],
                    "symbol": s["symbol"],
                    "filled": q,
                    "position": held,
                })

        self.observe_learning()

        return {
            "reconciled": rec,
            "open_orders": len(snap["open_orders"]),
        }

    def observe_learning(self) -> dict:
        """Persist broker marks and evaluate matured decisions in shadow mode."""
        now = self.clock()
        ps = self.proposals()

        active = {
            "proposed",
            "approved",
            "rejected",
            "submitted",
            "partially filled",
            "filled",
            "reconciled",
            "refused at submission",
        }

        for p in ps.values():
            if p["status"] not in active:
                continue

            q = self.b.price(p["symbol"])

            if q:
                self.learning.mark(
                    p["id"],
                    p["symbol"],
                    q[0],
                    now,
                )

        return self.learning.report(ps, now)

    # ---------------------------------------------------------------
    # Website state
    # ---------------------------------------------------------------

    def state(self, intel: dict | None = None) -> dict:
        snap_path = self.dir / "broker_snapshot.json"

        snap = (
            json.loads(snap_path.read_text())
            if snap_path.exists()
            else None
        )

        ver = self.j.verify()
        runs = self.j.records("proposal_run")
        proposals = self.proposals()

        learning = self.learning.report(
            proposals,
            self.clock(),
        )

        return {
            "generated": utc(self.clock()),
            "broker": snap,
            "proposals": sorted(
                proposals.values(),
                key=lambda p: p["created"],
                reverse=True,
            )[:60],
            "last_proposal_run": (
                runs[-1]["data"] if runs else None
            ),
            "journal_ok": ver.get("ok"),
            "kill_switch": self.risk.kill_switch(),
            "paused": self.risk.paused(),
            "limits": self.risk.describe(),
            "intelligence_health": (
                intel or {}
            ).get("health"),
            "intelligence": {
                k: (intel or {}).get(k)
                for k in (
                    "generated",
                    "counts",
                    "health",
                    "thesis_reviews",
                )
            } | {
                "events": (
                    (intel or {}).get("events") or []
                )[:40]
            } if intel else None,
            "learning": learning,
            "health": {
                "last_broker_sync": snap and snap["at"],
                "last_proposal_run": (
                    runs[-1]["ts"] if runs else None
                ),
                "last_intelligence": (
                    intel or {}
                ).get("generated"),
            },
        }


# -------------------------------------------------------------------
# Publishing
# -------------------------------------------------------------------

def publish(
    state: dict,
    url: str,
    token: str,
    access_id: str | None = None,
    access_secret: str | None = None,
    post=None,
) -> dict:
    """Publish desk state to the owner API."""
    import requests

    h = {
        "Authorization": f"Bearer {token}",
        "content-type": "application/json",
    }

    if access_id and access_secret:
        h.update({
            "CF-Access-Client-Id": access_id,
            "CF-Access-Client-Secret": access_secret,
        })

    post = post or requests.post

    r = post(
        url.rstrip("/") + "/api/desk/state",
        data=json.dumps(state, default=str),
        headers=h,
        timeout=30,
    )

    return (
        r.json()
        if r.status_code == 200
        else {"error": f"HTTP {r.status_code}"}
    )


def _broker(a):
    if a.broker == "ibkr":
        from .ibkr import IBKRBroker
        return IBKRBroker(port=a.port)

    from .broker import SimBroker
    return SimBroker()


# -------------------------------------------------------------------
# CLI
# -------------------------------------------------------------------

def main(argv=None) -> int:
    load_local_desk_environment()

    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    ap.add_argument(
        "cmd",
        choices=[
            "sync",
            "propose",
            "approve",
            "reject",
            "submit",
            "monitor",
            "loop",
            "status",
            "kill",
            "resume",
        ],
    )

    ap.add_argument("id", nargs="?")
    ap.add_argument("--note", default="")
    ap.add_argument(
        "--broker",
        choices=["ibkr", "sim"],
        default="ibkr",
    )
    ap.add_argument("--port", type=int, default=4002)
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--state", type=Path, default=Path("paper/desk"))
    ap.add_argument("--every", type=int, default=600)
    ap.add_argument(
        "--site",
        default=os.environ.get("MC_SITE_URL"),
    )

    a = ap.parse_args(argv)

    d = Desk(
        _broker(a),
        a.docs,
        a.state,
    )

    if a.cmd in ("kill", "resume"):
        d.risk.set_flag(
            "KILL",
            a.cmd == "kill",
            a.note,
        )

        if a.cmd == "kill":
            try:
                d.b.connect()
                d.b.cancel_all()
            except Exception as e:
                print(f"cancel_all failed: {e}")

        r = {
            "kill_switch": d.risk.kill_switch()
        }

    elif a.cmd == "sync":
        r = d.sync()

    elif a.cmd == "propose":
        r = d.propose(reason="manual")

    elif a.cmd in ("approve", "reject"):
        r = d.decide(
            a.id,
            a.cmd == "approve",
            a.note,
        )

    elif a.cmd == "submit":
        r = d.submit()

    elif a.cmd == "monitor":
        r = d.monitor()

    elif a.cmd == "status":
        r = d.state()

    else:
        return loop(d, a)

    print(
        json.dumps(r, indent=1, default=str)
    )

    return 0


# -------------------------------------------------------------------
# Automated paper loop
# -------------------------------------------------------------------

def loop(d: Desk, a) -> int:
    """Run the scheduled paper-trading review cycle."""
    import os

    from .. import intel_pipeline as IP

    last_prop_day = None

    while True:
        t0 = time.time()
        res = {"at": utc()}

        try:
            snap = d.sync()

            intel = IP.run(
                d.docs,
                d.dir / "intel",
                held={
                    s: 1
                    for s in snap["positions"]
                },
            )

            (
                d.dir / "intelligence.json"
            ).write_text(
                json.dumps(intel, default=str)
            )

            for review in intel.get("thesis_reviews", []):
                d.learning.thesis_review(review)

            trig = [
                e
                for e in intel["events"]
                if e.get("new")
                and e["action"] == "thesis review"
            ]

            day = utc()[:10]

            if last_prop_day != day or trig:
                why = (
                    "event: " + trig[0]["headline"][:80]
                    if trig
                    else (
                        "weekly strategic review"
                        if datetime.now(timezone.utc).weekday() == 0
                        else "daily portfolio review"
                    )
                )

                res["propose"] = d.propose(
                    intel,
                    why,
                )["summary"]

                last_prop_day = day

            if a.site and os.environ.get("DESK_TOKEN"):
                res["approvals"] = pull_approvals(
                    d,
                    a.site,
                )

            res["submit"] = d.submit()
            res["monitor"] = d.monitor()

            if a.site and os.environ.get("DESK_TOKEN"):
                res["publish"] = publish(
                    d.state(intel),
                    a.site,
                    os.environ["DESK_TOKEN"],
                    os.environ.get("CF_ACCESS_CLIENT_ID"),
                    os.environ.get("CF_ACCESS_CLIENT_SECRET"),
                )

        except Exception as e:
            res["error"] = (
                f"{type(e).__name__}: {e}"
            )[:300]

            d.j.append("cycle_error", res)

        print(
            json.dumps(res, default=str)[:2000],
            flush=True,
        )

        time.sleep(
            max(30, a.every - (time.time() - t0))
        )


def pull_approvals(d: Desk, site: str, get=None) -> list:
    """Apply website decisions; submission revalidates every approval."""
    import os
    import requests

    h = {
        "Authorization": f"Bearer {os.environ['DESK_TOKEN']}"
    }

    if os.environ.get("CF_ACCESS_CLIENT_ID"):
        h.update({
            "CF-Access-Client-Id": os.environ["CF_ACCESS_CLIENT_ID"],
            "CF-Access-Client-Secret": os.environ.get(
                "CF_ACCESS_CLIENT_SECRET", ""
            ),
        })

    r = (
        get or requests.get
    )(
        site.rstrip("/") + "/api/desk/decisions",
        headers=h,
        timeout=30,
    )

    out = []

    if r.status_code != 200:
        return [
            {"error": f"HTTP {r.status_code}"}
        ]

    for x in r.json().get("decisions", []):
        try:
            d.decide(
                x["id"],
                x["decision"] == "approve",
                x.get("note", ""),
                by=f"owner (website, {x.get('by', '')})",
            )

            out.append({
                "id": x["id"],
                "applied": x["decision"],
            })

        except (KeyError, ValueError) as e:
            out.append({
                "id": x.get("id"),
                "skipped": str(e)[:120],
            })

    return out


if __name__ == "__main__":
    raise SystemExit(main())