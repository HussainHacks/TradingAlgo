"""Independent regressions for order safety, quote bounds and information timing."""

from datetime import UTC, datetime, timedelta

import pytest

from apex.engine import AlpacaPaper, Bar, Paper, advance, assert_account, initial


def test_paper_cancel_failure_preserves_halt_and_reservation(tmp_path, monkeypatch):
    broker = AlpacaPaper(tmp_path / "external.db")
    remote = {
        "id": "4d854156-96ce-469a-86bb-f2de4c33e761",
        "status": "new",
        "filled_qty": "0",
    }
    attempts = []

    def call(method, path, body=None):
        if method == "POST":
            remote.update(body)
            return remote
        if method == "DELETE":
            assert path == "orders/" + remote["id"]
            attempts.append(path)
            if len(attempts) == 1:
                raise TimeoutError
            remote["status"] = "canceled"
            return None
        if path.startswith("orders:"):
            return remote
        return {
            "clock": {"is_open": True},
            "account": {"cash": 100000},
            "orders?status=open": [],
            "positions": [],
        }[path]

    monkeypatch.setattr(broker, "_request", call)
    broker.submit(candle(datetime.now(UTC), crypto=False), 0.05)
    with pytest.raises(TimeoutError):
        broker.kill()
    assert broker.snapshot()["killed"] and broker.snapshot()["reserved"]
    broker.kill()
    final = broker.snapshot()
    assert final["killed"] and not final["reserved"]
    assert final["orders"][-1]["status"] == "canceled"


def candle(t, symbol="A", **quotes):
    return Bar(t, symbol, 100, 110, 90, 100, 1_000_000, **quotes)


def test_emergency_still_allows_flattening(tmp_path):
    paper = Paper(tmp_path / "review.db")
    now = datetime.now(UTC) - timedelta(seconds=15)
    paper.step(candle(now), 0.05)
    booked = paper.step(candle(now + timedelta(seconds=1)), None)
    assert booked["positions"]["A"]["qty"] > 0
    paper.kill()
    with pytest.raises(ValueError):
        paper.step(candle(now + timedelta(seconds=2)), 0.10)
    paper.step(candle(now + timedelta(seconds=3)), 0)
    flat = paper.step(candle(now + timedelta(seconds=4)), 0)
    assert flat["killed"] and flat["positions"]["A"]["qty"] == 0
    assert_account(flat)


def test_opening_quotes_bound_market_fills():
    s = initial(100_000)
    now = datetime(2020, 1, 1, tzinfo=UTC)
    advance(s, candle(now), 0.05)
    buy = advance(s, candle(now + timedelta(days=1), bid=109, ask=110), 0)
    sell = advance(s, candle(now + timedelta(days=2), bid=90, ask=91), None)
    assert buy["fill_price"] >= 110
    assert 0 < sell["fill_price"] <= 90
    assert_account(s)


def test_single_bar_ledger_cannot_mix_close_and_open_information():
    s = initial(100_000)
    now = datetime(2020, 1, 1, tzinfo=UTC)
    advance(s, candle(now), 0.05)
    next_time = now + timedelta(days=1)
    advance(s, candle(next_time), None)
    with pytest.raises(ValueError):
        advance(s, candle(next_time, "B"), 0.05)
