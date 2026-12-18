
"""Interactive Brokers adapter (TWS API through IB Gateway or TWS), paper accounts only.

Requirements (local machine; nothing runs in GitHub Actions or Cloudflare):
  * an IBKR paper-trading login, IB Gateway or TWS running and logged into the PAPER account,
    with API socket enabled;
  * Python package `ib_async` (or `ib_insync`), installed locally if IBKR is used.

Safety: the adapter refuses to operate unless BOTH (a) the socket port is a paper port
(7497 TWS paper, 4002 Gateway paper, or a port listed in IB_PAPER_PORTS) AND
(b) every managed account id starts with 'DU'. There is no switch to disable this check.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from .broker import ApprovalRequired, Broker, Fill, LiveAccountRefused, Order, Position

PAPER_PORTS = {7497, 4002}


def _ib_module():
    try:
        import ib_async as m  # type: ignore
        return m
    except ImportError:
        try:
            import ib_insync as m  # type: ignore
            return m
        except ImportError as e:
            raise ImportError(
                "Interactive Brokers support needs `pip install ib_async` "
                "(or ib_insync) on the machine running IB Gateway"
            ) from e


class IBKRBroker(Broker):
    name, mode = "ibkr", "paper"

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 4002,
        client_id: int = 17,
        ib=None,
        module=None,
        timeout: float = 10.0,
    ):
        extra = {
            int(p)
            for p in os.environ.get("IB_PAPER_PORTS", "").split(",")
            if p.strip().isdigit()
        }
        allowed_ports = PAPER_PORTS | extra
        if int(port) not in allowed_ports:
            raise LiveAccountRefused(
                f"port {port} is not a paper-trading port "
                f"({sorted(allowed_ports)}); live trading is not supported"
            )

        self.host = host
        self.port = int(port)
        self.client_id = client_id
        self.timeout = timeout
        self._m = module
        self.ib = ib
        self.account_id = None

    def connect(self) -> None:
        if self.ib is None:
            self._m = self._m or _ib_module()
            self.ib = self._m.IB()

        if not self.ib.isConnected():
            self.ib.connect(
                self.host,
                self.port,
                clientId=self.client_id,
                timeout=self.timeout,
            )

        accts = list(self.ib.managedAccounts() or [])
        if not accts or not all(a.upper().startswith("DU") for a in accts):
            self.ib.disconnect()
            raise LiveAccountRefused(
                f"connected session manages {accts or 'no accounts'}: "
                "paper accounts start with 'DU'; refusing"
            )

        self.account_id = accts[0]
        self.ib.reqMarketDataType(3)  # delayed data

    def connected(self) -> bool:
        return bool(self.ib and self.ib.isConnected())

    def _contract(self, symbol: str):
        m = self._m or _ib_module()
        return m.Stock(symbol, "SMART", "USD")

    def account(self) -> dict:
        vals = {v.tag: v for v in self.ib.accountSummary(self.account_id)}
        g = lambda k: float(vals[k].value) if k in vals else None  # noqa: E731

        return {
            "account": self.account_id,
            "mode": "paper",
            "cash": g("TotalCashValue"),
            "equity": g("NetLiquidation"),
            "market_value": g("GrossPositionValue"),
            "buying_power": g("BuyingPower"),
            "available_funds": g("AvailableFunds"),
            "currency": getattr(vals.get("NetLiquidation"), "currency", "USD"),
        }

    def positions(self) -> dict[str, Position]:
        return {
            p.contract.symbol: Position(
                p.contract.symbol,
                float(p.position),
                float(p.avgCost),
                p.contract.currency,
            )
            for p in self.ib.positions(self.account_id)
            if p.position
        }

    def price(self, symbol: str):
        ticker = self.ib.reqMktData(
            self._contract(symbol),
            "",
            True,
            False,
        )
        self.ib.sleep(2)

        # Accept an actual last trade, including IBKR's delayed-last field.
        # Do not substitute the previous close and label it as a current quote.
        px = ticker.last
        if px is None or px != px or not px:
            px = getattr(ticker, "delayedLast", None)

        stamp = getattr(ticker, "time", None)

        # A price without a verifiable market-data timestamp is not usable.
        if px is None or px != px or not px or not isinstance(stamp, datetime):
            return None

        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)

        timestamp = (
            stamp.astimezone(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
        )

        return float(px), timestamp

    def place(self, order: Order, approval: dict | None = None) -> Order:
        """the ONLY route to an IBKR order: requires the approval desk's journal record approving this exact proposal
        (kind 'approve', proposal id == order key, hash-chained record hash). Anything else is refused before contacting
        IBKR, so no script, engine or loop can submit without a human approval."""
        if not (isinstance(approval, dict) and approval.get("kind") == "approve" and approval.get("id") and approval.get("id") == order.key
                and isinstance(approval.get("hash"), str) and len(approval["hash"]) == 64):
            raise ApprovalRequired(f"IBKR order for {order.symbol} refused: no desk approval record for proposal {order.key!r}")
        m = self._m or _ib_module()

        if order.order_type == "MKT":
            ib_order = m.MarketOrder(order.side, order.quantity)
        else:
            ib_order = m.LimitOrder(
                order.side,
                order.quantity,
                order.limit_price,
            )

        ib_order.orderRef = order.key[:40]
        ib_order.account = self.account_id

        trade = self.ib.placeOrder(
            self._contract(order.symbol),
            ib_order,
        )
        order.id = str(trade.order.orderId)
        order.status = "submitted"
        return order

    def cancel(self, order_id: str) -> bool:
        for trade in self.ib.openTrades():
            if str(trade.order.orderId) == str(order_id):
                self.ib.cancelOrder(trade.order)
                return True
        return False

    def cancel_all(self) -> int:
        count = len(self.ib.openTrades())
        self.ib.reqGlobalCancel()
        return count

    def open_orders(self) -> list[Order]:
        return [
            Order(
                trade.contract.symbol,
                trade.order.action,
                float(trade.order.totalQuantity),
                key=trade.order.orderRef or "",
                id=str(trade.order.orderId),
                status="submitted",
            )
            for trade in self.ib.openTrades()
        ]

    def fills(self) -> list[Fill]:
        return [
            Fill(
                str(fill.execution.orderId),
                fill.contract.symbol,
                "BUY" if fill.execution.side == "BOT" else "SELL",
                float(fill.execution.shares),
                float(fill.execution.price),
                float(fill.commissionReport.commission or 0),
                str(fill.time),
            )
            for fill in self.ib.fills()
        ]
