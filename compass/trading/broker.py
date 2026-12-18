"""Broker-neutral model and adapter interface, plus SimBroker (local simulated execution).

The engine talks only to `Broker`; IBKR (ibkr.py) and the simulator implement it, so the strategy is not coupled to
one broker. Every adapter must report `mode` ('paper' or 'simulated') and raise LiveAccountRefused for anything else.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


class ApprovalRequired(PermissionError):
    """an order to a real (paper) broker without a desk approval record"""


class LiveAccountRefused(RuntimeError):
    """Raised when an adapter detects a live (non-paper) account or session. Live trading needs explicit human approval
    and a separate, reviewed implementation; it is not part of this system."""


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Order:
    symbol: str
    side: str                      # BUY | SELL
    quantity: float
    order_type: str = "MKT"        # MKT | LMT
    limit_price: float | None = None
    key: str = ""                  # idempotency key: one order per key (duplicate-order prevention)
    reason: str = ""
    id: str = ""
    status: str = "new"            # new | submitted | filled | cancelled | rejected
    created: str = field(default_factory=now_iso)


@dataclass
class Fill:
    order_id: str
    symbol: str
    side: str
    quantity: float
    price: float
    commission: float
    time: str = field(default_factory=now_iso)


@dataclass
class Position:
    symbol: str
    quantity: float
    avg_cost: float
    currency: str = "USD"


class Broker:
    """Adapter interface. Prices are the broker's (or data source's) latest prices with timestamps."""
    name = "abstract"
    mode = "unknown"

    def connect(self) -> None: ...
    def connected(self) -> bool: return False
    def account(self) -> dict: raise NotImplementedError
    def positions(self) -> dict[str, Position]: raise NotImplementedError
    def price(self, symbol: str) -> tuple[float, str] | None: raise NotImplementedError
    def place(self, order: Order, approval: dict | None = None) -> Order: raise NotImplementedError
    def cancel(self, order_id: str) -> bool: raise NotImplementedError
    def cancel_all(self) -> int: raise NotImplementedError
    def open_orders(self) -> list[Order]: raise NotImplementedError
    def fills(self) -> list[Fill]: raise NotImplementedError


def ib_commission(qty: float, price: float) -> float:
    """IBKR Pro fixed-rate style US equity commission: USD 0.005/share, min USD 1, max 1% of trade value. A modelling
    assumption (check IBKR's current schedule); exchange and regulatory fees are not modelled."""
    q = abs(qty)
    return float(min(max(1.0, 0.005 * q), 0.01 * q * price)) if q else 0.0


class SimBroker(Broker):
    """Deterministic simulated broker: market orders fill at the latest price ± slippage (bps) with ib_commission;
    limit orders fill only if marketable. Cash and positions are tracked; shorting is refused unless allowed."""
    name, mode = "sim", "simulated"

    def __init__(self, cash: float = 100_000.0, prices: dict | None = None, slippage_bps: float = 5.0, allow_short: bool = False, clock=now_iso):
        self.cash, self.slip, self.allow_short, self.clock = float(cash), slippage_bps / 1e4, allow_short, clock
        self._prices = dict(prices or {})          # symbol -> (price, as_of)
        self._pos: dict[str, Position] = {}
        self._orders: list[Order] = []
        self._fills: list[Fill] = []
        self._n = 0
        self._connected = False

    def connect(self) -> None:
        self._connected = True

    def connected(self) -> bool:
        return self._connected

    def set_price(self, symbol: str, price: float, as_of: str | None = None) -> None:
        self._prices[symbol] = (float(price), as_of or self.clock())

    def price(self, symbol):
        return self._prices.get(symbol)

    def positions(self):
        return {k: v for k, v in self._pos.items() if abs(v.quantity) > 1e-9}

    def account(self):
        mv = sum(p.quantity * (self._prices.get(s, (p.avg_cost,))[0]) for s, p in self.positions().items())
        return {"account": "SIM", "mode": self.mode, "cash": self.cash, "market_value": mv, "equity": self.cash + mv, "currency": "USD"}

    def place(self, order: Order, approval: dict | None = None) -> Order:      # simulator: approval optional (simulation)
        if not self._connected:
            raise ConnectionError("broker not connected")
        self._n += 1
        order.id = order.id or f"SIM-{self._n}"
        px = self._prices.get(order.symbol)
        held = self._pos.get(order.symbol, Position(order.symbol, 0.0, 0.0)).quantity
        if px is None or order.quantity <= 0 or not math.isfinite(order.quantity):
            order.status = "rejected"
            order.reason += " | no price or invalid quantity"
        elif order.side == "SELL" and not self.allow_short and order.quantity > held + 1e-9:
            order.status = "rejected"
            order.reason += " | short selling not allowed"
        else:
            fill = px[0] * (1 + self.slip if order.side == "BUY" else 1 - self.slip)
            if order.order_type == "LMT" and order.limit_price is not None and ((order.side == "BUY" and fill > order.limit_price) or (order.side == "SELL" and fill < order.limit_price)):
                order.status = "submitted"           # resting; not marketable
            else:
                com = ib_commission(order.quantity, fill)
                sgn = 1 if order.side == "BUY" else -1
                cost = sgn * order.quantity * fill + com
                if order.side == "BUY" and cost > self.cash + 1e-6:
                    order.status = "rejected"
                    order.reason += " | insufficient cash (no leverage in simulation)"
                else:
                    self.cash -= cost
                    p = self._pos.setdefault(order.symbol, Position(order.symbol, 0.0, 0.0))
                    nq = p.quantity + sgn * order.quantity
                    if sgn > 0:
                        p.avg_cost = (p.avg_cost * p.quantity + order.quantity * fill) / nq if nq else 0.0
                    p.quantity = nq
                    self._fills.append(Fill(order.id, order.symbol, order.side, order.quantity, fill, com, self.clock()))
                    order.status = "filled"
        self._orders.append(order)
        return order

    def cancel(self, order_id):
        for o in self._orders:
            if o.id == order_id and o.status == "submitted":
                o.status = "cancelled"
                return True
        return False

    def cancel_all(self):
        return sum(self.cancel(o.id) for o in list(self._orders) if o.status == "submitted")

    def open_orders(self):
        return [o for o in self._orders if o.status == "submitted"]

    def fills(self):
        return list(self._fills)

    def state(self) -> dict:
        """serialisable state so a simulated paper account persists between runs"""
        return {"cash": self.cash, "positions": {k: asdict(v) for k, v in self._pos.items()}, "n": self._n,
                "fills": [asdict(f) for f in self._fills[-500:]]}

    def restore(self, st: dict) -> None:
        self.cash, self._n = st.get("cash", self.cash), st.get("n", 0)
        self._pos = {k: Position(**v) for k, v in (st.get("positions") or {}).items()}
        self._fills = [Fill(**f) for f in st.get("fills") or []]
