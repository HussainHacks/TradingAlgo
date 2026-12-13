import sqlite3
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from apex.engine import (
    AlpacaPaper,
    Bar,
    Limits,
    Paper,
    advance,
    assert_account,
    initial,
    simulate,
)


def bar(n=0, price=100.0, volume=1e6, **kw):
    return Bar(
        datetime.now(UTC) - timedelta(seconds=100 - n),
        "AAA",
        price,
        price,
        price,
        price,
        volume,
        **kw,
    )


def test_timing():
    data = pd.DataFrame(
        {
            "open": [100, 120, 140],
            "close": [100, 120, 140],
            "low": [100, 120, 140],
            "high": [100, 120, 140],
            "volume": [1e6, 1e6, 0],
        },
        index=pd.date_range("2020", periods=3, tz="UTC"),
    )
    out = simulate(data, pd.Series([1.0, 0.0, 0.0], index=data.index))
    assert out.qty.iloc[0] == 0 and out.fill_price.iloc[1] == pytest.approx(120.12)
    assert out.qty.iloc[2] == 0 and out.cash.iloc[2] == pytest.approx(
        100000 + out.realized.iloc[2]
    )
    assert out.exposure.max() <= 0.1
    assert out.cost.sum() == pytest.approx(
        out.qty.iloc[1] * (120 * 0.005004 + 140 * 0.004996)
    )
    assert (
        simulate(data, pd.Series([1.0, 0.0, 0.0], index=data.index), delay=2).qty.iloc[
            1
        ]
        == 0
    )
    with pytest.raises(ValueError):
        simulate(data.iloc[::-1], pd.Series(dtype=float))


@given(
    st.lists(
        st.tuples(st.integers(1, 1000), st.floats(min_value=0, max_value=1)),
        min_size=2,
        max_size=25,
    )
)
def test_book(path):
    s = initial(100000)
    for n, (price, w) in enumerate(path):
        advance(s, bar(n, price), w)
        assert_account(s)
        for order in s["orders"]:
            if "fill_qty" in order:
                assert "risk approved" in [
                    e["status"] for e in s["events"] if e["id"] == order["id"]
                ]


def test_actions():
    s = initial(100000)
    advance(s, bar(), 0.1)
    advance(s, bar(1), 0)
    qty = s["positions"]["AAA"]["qty"]
    advance(s, bar(2, 50, split=2, dividend=1), None)
    assert s["income"] == 2 * qty
    assert s["history"][-1]["fill_qty"] == -2 * qty
    assert_account(s)


@pytest.mark.parametrize(
    "kind,trigger,status",
    [
        ("stop", 90, "partially filled"),
        ("limit", 100, "canceled"),
        ("market", None, "partially filled"),
    ],
)
def test_ioc(kind, trigger, status):
    s = initial(100000)
    advance(s, bar(volume=1000), 1, kind=kind, trigger=trigger)
    advance(s, bar(1), None)
    assert status in [e["status"] for e in s["events"]]
    assert s["orders"][0]["status"] == "canceled"
    assert s["positions"]["AAA"]["qty"] <= 1


def test_restart(tmp_path):
    path = tmp_path / "app.db"
    paper = Paper(path)
    b = bar()
    first = paper.step(b, 0.1)
    assert Paper(path).step(b, 0.1) == first
    with pytest.raises(ValueError):
        paper.step(b, 1)
    with pytest.raises(ValueError):
        paper.step(bar(-500), 1)
    paper.kill()
    assert Paper(path).snapshot()["killed"]
    with pytest.raises(ValueError):
        paper.step(bar(1), 1)
    with sqlite3.connect(path) as db:
        db.execute(
            """UPDATE apex_ledger SET body='{"cash":0,"capital":1,"income":0,"realized":0,"positions":{},"equity":1}'"""
        )
    with pytest.raises(ValueError):
        Paper(path)


def test_risk():
    s = initial(100000)
    advance(s, bar(), 1)
    advance(s, bar(1), 1)
    advance(s, bar(2, 50), 1)
    assert s["history"][-1]["status"] == "rejected"
    advance(s, bar(3, 50), 0)
    advance(s, bar(4, 50), 0)
    assert s["positions"]["AAA"]["qty"] == 0
    with pytest.raises(ValueError):
        Limits(asset=2)
    for b in [bar(session=False), bar(price=0), bar(bid=4, ask=3)]:
        with pytest.raises(ValueError):
            advance(s, b, None)


@pytest.mark.parametrize("timeout", [True, False])
def test_paper_broker(tmp_path, monkeypatch, timeout):
    broker = AlpacaPaper(tmp_path / "ext.db")
    order = {}

    def request(method, path, body=None):
        if method == "POST":
            order.update(body)
            if timeout:
                raise TimeoutError
            return {}
        if path.startswith("orders:"):
            return dict(
                **order,
                status="filled",
                filled_qty=order["qty"],
                filled_avg_price="100",
            )
        return {
            "orders?status=open": [],
            "clock": {"is_open": True},
            "account": {"cash": 100000 - 100 * int(order.get("qty", 0))},
            "positions": [{"symbol": "AAA", "qty": order["qty"]}] if order else [],
        }[path]

    monkeypatch.setattr(broker, "_request", request)
    if timeout:
        with pytest.raises(TimeoutError):
            broker.submit(bar(crypto=False), 0.1)
        assert broker.snapshot()["reserved"]["status"] == "unknown"
    else:
        broker.submit(bar(crypto=False), 0.1)
    s = broker.reconcile()
    assert s["positions"]["AAA"]["qty"] == int(order["qty"])
    assert broker.reconcile() == s
    with pytest.raises(ValueError):
        broker.submit(bar(), 1)
    with pytest.raises(ValueError):
        broker.step(bar(), 1)
