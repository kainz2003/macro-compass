"""Autonomous paper portfolio: execution timing, accounting, idempotency, halts, dividends, signals, performance.
Synthetic prices only (deterministic)."""
import json
from datetime import date, timedelta

import numpy as np
import pytest

from compass.autopilot import config as C
from compass.autopilot import performance as P
from compass.autopilot import signals as S
from compass.autopilot.data import PriceBook, close_utc
from compass.autopilot.engine import Autopilot, ledger_state


def bdays(n, start=date(2024, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def write_prices(docs, n=420, retrieved="2030-01-01T00:00:00Z", divs=None, shock=None):
    rng = np.random.default_rng(7)
    ds = bdays(n)
    (docs / "market/prices").mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(C.symbols(C.load())):
        r = rng.normal(0.0003 + 0.0001 * (i % 5), 0.01, n)
        if shock and s in shock:
            r[-1] = shock[s]
        c = 50 * np.exp(np.cumsum(r))
        o = np.r_[c[0], c[:-1] * (1 + rng.normal(0, 0.002, n - 1))]
        bars = [
            [
                d,
                float(o[k]),
                float(max(o[k], c[k])),
                float(min(o[k], c[k])),
                float(c[k]),
                float(c[k]),
                2e6,
            ]
            for k, d in enumerate(ds)
        ]
        (docs / f"market/prices/{s}.json").write_text(
            json.dumps({
                "symbol": s,
                "retrieved_at": retrieved,
                "bars": bars,
                "dividends": (divs or {}).get(s, []),
            })
        )
    return ds


def gov(docs):
    (docs / "research").mkdir(exist_ok=True)
    (docs / "research/governance.json").write_text(
        json.dumps({
            "generated": "2024-01-01",
            "registry_chain_valid": True,
            "registry": {"rejected_or_locked": []},
        })
    )


def run(docs, tmp, d, replay=True, **kw):
    now = close_utc(d).replace(minute=45) if not kw.get("now") else kw["now"]
    return Autopilot(
        docs, tmp, now=now, replay=replay, out=docs / "autopilot"
    ).run()


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    write_prices(d)
    gov(d)
    return d


def test_orders_fill_at_next_open_and_reconcile(docs, tmp_path):
    ds = bdays(420)

    r1 = run(docs, tmp_path, ds[300])
    assert r1["status"] == "completed"
    assert r1["orders"] > 5
    assert r1["fills"] == 0

    st = json.loads((docs / "autopilot/state.json").read_text())
    assert st["positions"] == {}
    assert st["cash"] == pytest.approx(1_000_000)

    r2 = run(docs, tmp_path, ds[301])
    assert r2["fills"] == min(r1["orders"], 10)

    ap = Autopilot(docs, tmp_path, out=docs / "autopilot")
    fills = [r["data"] for r in ap.ledger.records("fill")]

    # Verify the daily limit using the persistent ledger.
    assert all(
        sum(f["execution_date"] == d for f in fills) <= 10
        for d in {f["execution_date"] for f in fills}
    )

    assert len(fills) > 0

    # Check execution pricing against an actual fill, not a specific symbol.
    sample = fills[0]
    bars = json.loads(
        (docs / f"market/prices/{sample['symbol']}.json").read_text()
    )["bars"]

    execution_bar = next(
        row for row in bars if row[0] == ds[301]
    )

    assert sample["execution_date"] == ds[301]
    assert sample["reference_price"] == pytest.approx(execution_bar[1])
    assert sample["cost"] > 0

    if sample["side"] == "BUY":
        assert sample["price"] > sample["reference_price"]
    else:
        assert sample["price"] < sample["reference_price"]

    rep = ledger_state(ap.ledger.records(), 1_000_000)
    st2 = json.loads((docs / "autopilot/state.json").read_text())["cash"]

    assert rep["cash"] == pytest.approx(st2)
    assert rep["cash"] > 0

    nav = rep["cash"] + sum(
        q * json.loads(
            (docs / f"market/prices/{s}.json").read_text()
        )["bars"][301][4]
        for s, q in rep["positions"].items()
    )

    assert json.loads(
        (docs / "autopilot/latest.json").read_text()
    )["nav"] == pytest.approx(nav)

    assert ap.ledger.verify()["ok"]
    assert st2 > 0


def test_rerun_is_idempotent(docs, tmp_path):
    ds = bdays(420)

    run(docs, tmp_path, ds[300])
    run(docs, tmp_path, ds[301])

    n_led = len(
        (docs / "autopilot/ledger.jsonl").read_text().splitlines()
    )
    n_jr = len(
        (docs / "autopilot/journal.jsonl").read_text().splitlines()
    )

    r = run(docs, tmp_path, ds[301])

    assert r["status"] == "already_completed"
    assert r["fills"] == 0

    assert len(
        (docs / "autopilot/ledger.jsonl").read_text().splitlines()
    ) == n_led

    assert len(
        (docs / "autopilot/journal.jsonl").read_text().splitlines()
    ) == n_jr


def test_partial_bar_is_not_a_close(tmp_path):
    docs = tmp_path / "docs"
    ds = write_prices(docs, retrieved="2030-01-01T00:00:00Z")

    pb = PriceBook(
        docs,
        ["SPY"],
        close_utc(ds[-1]) - timedelta(hours=3),
    )

    assert pb.last_date("SPY") == ds[-2]
    assert pb.open_after("SPY", ds[-2])[0] == ds[-1]


def test_stale_data_halts_without_orders(docs, tmp_path):
    ds = bdays(420)

    r = run(
        docs,
        tmp_path,
        ds[-1],
        replay=False,
        now=close_utc(ds[-1]) + timedelta(days=10),
    )

    assert r["halts"]
    assert "stale" in r["halts"][0]
    assert r["orders"] == 0

    j = [
        json.loads(x)
        for x in (docs / "autopilot/journal.jsonl").read_text().splitlines()
    ]

    assert j[-1]["status"] == "halted"
    assert "halted" in j[-1]["summary"]


def test_price_disagreement_and_tampering_halt(docs, tmp_path):
    ds = bdays(420)
    now = lambda d: close_utc(d) + timedelta(hours=1)

    run(docs, tmp_path, ds[-3], replay=False, now=now(ds[-3]))
    run(docs, tmp_path, ds[-2], replay=False, now=now(ds[-2]))

    spy = json.loads(
        (docs / "market/prices/SPY.json").read_text()
    )["bars"][-1][4]

    (docs / "market/quotes.json").write_text(
        json.dumps({
            "quotes": {
                "SPY": {
                    "last": spy * 1.10,
                    "bar_date": ds[-1],
                }
            }
        })
    )

    r = run(
        docs,
        tmp_path,
        ds[-1],
        replay=False,
        now=now(ds[-1]),
    )

    assert any("disagree" in h for h in r["halts"])
    assert r["orders"] == 0

    p = docs / "autopilot/ledger.jsonl"
    lines = p.read_text().splitlines()

    rec = json.loads(lines[2])
    rec["data"]["quantity"] = 1.0
    lines[2] = json.dumps(rec)

    p.write_text("\n".join(lines) + "\n")

    st = docs / "autopilot/state.json"
    s = json.loads(st.read_text())
    s["last_cycle"] = None
    st.write_text(json.dumps(s))

    r2 = Autopilot(
        docs,
        tmp_path,
        now=now(ds[-1]),
        replay=False,
        out=docs / "autopilot",
    ).run()

    assert any("hash chain" in h for h in r2["halts"])


def test_dividends_credited_to_holders(tmp_path):
    docs = tmp_path / "docs"
    ds = bdays(420)

    write_prices(
        docs,
        divs={"SPY": [[ds[305], 1.5]]},
    )
    gov(docs)

    for d in ds[300:307]:
        run(docs, tmp_path, d)

    ap = Autopilot(docs, tmp_path, out=docs / "autopilot")

    dv = [
        r["data"]
        for r in ap.ledger.records("dividend")
    ]

    q = ledger_state(
        ap.ledger.records(),
        1e6,
    )["positions"]["SPY"]

    assert len(dv) == 1
    assert dv[0]["amount"] == pytest.approx(q * 1.5)


def test_limits_drawdown_and_locks(docs, tmp_path):
    ap = Autopilot(docs, tmp_path, out=docs / "autopilot")

    w = ap._limits({
        "SPY": 0.9,
        "EWJ": 0.5,
        "XLK": 0.3,
    })

    assert w["SPY"] <= 0.45
    assert w["EWJ"] <= 0.15
    assert w["XLK"] <= 0.15

    ev = {
        "momentum_12_1": {
            "samples": 40,
            "t": 3.0,
            "posterior_ic": 0.03,
        },
        "trend_200": {
            "samples": 10,
            "t": 3.0,
            "posterior_ic": 0.03,
        },
        "low_vol": {
            "samples": 40,
            "t": 3.0,
            "posterior_ic": 0.03,
        },
    }

    v = S.validated(ev, {"low_vol"})

    assert v == {
        "momentum_12_1": 0.03,
        "trend_200": 0.0,
        "low_vol": 0.0,
    }