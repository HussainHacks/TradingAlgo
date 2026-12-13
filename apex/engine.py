"""Single-bar IOC simulator. Commission 40/1 bp crypto/ETF plus 10/4 bp
half spread and adverse impact per side. Quotes (when supplied) are opening
quotes and can widen that estimate. Liquidity uses the previous bar only.
"""

import json
import math
import os
import sqlite3
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from statistics import pstdev

import pandas as pd


@dataclass(frozen=True)
class Bar:
    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    crypto: bool = True
    sector: str = "unknown"
    split: float = 1.0
    dividend: float = 0.0
    session: bool = True
    bid: float | None = None
    ask: float | None = None

    def check(self, paper=False):
        if (
            self.timestamp.utcoffset() is None
            or self.timestamp.utcoffset().total_seconds() != 0
            or not self.session
            or not self.symbol.strip()
            or not self.sector.strip()
        ):
            raise ValueError("session or metadata")
        if (
            paper
            and not 0 <= (datetime.now(UTC) - self.timestamp).total_seconds() <= 300
        ):
            raise ValueError("stale")
        if not all(
            map(
                math.isfinite,
                [
                    self.low,
                    self.high,
                    self.close,
                    self.open,
                    self.volume,
                    self.split,
                    self.dividend,
                ],
            )
        ) or not (
            0
            < self.low
            <= min(self.open, self.close)
            <= max(self.open, self.close)
            <= self.high
            and self.volume >= 0
            and self.split > 0
            and self.dividend >= 0
        ):
            raise ValueError("invalid bar")
        if (self.bid, self.ask) != (None, None) and not (
            self.bid and self.ask and 0 < self.bid <= self.ask < math.inf
        ):
            raise ValueError("quote")


@dataclass(frozen=True)
class Limits:
    trade: float = 0.005
    asset: float = 0.10
    sector: float = 0.25
    crypto: float = 0.15
    gross: float = 1.0
    daily: float = 0.02
    weekly: float = 0.04
    warning: float = 0.05
    emergency: float = 0.10
    volatility: float = 0.10
    participation: float = 0.001

    def __post_init__(self):
        if not all(0 < x <= 1 for x in asdict(self).values()):
            raise ValueError("limits")


def initial(capital):
    if not 0 < capital < math.inf:
        raise ValueError("capital")
    return {
        "capital": capital,
        "cash": capital,
        "equity": capital,
        "peak": capital,
        "killed": False,
        "positions": {},
        "orders": [],
        "events": [],
        "history": [],
        "costs": 0.0,
        "realized": 0.0,
        "income": 0.0,
        "last": None,
    }


def mark(s):
    s["equity"] = s["cash"] + sum(
        p["qty"] * p["price"] for p in s["positions"].values()
    )
    s["peak"] = max(s["peak"], s["equity"])
    return s["equity"]


def check_breakers(s, limits):
    if s["equity"] <= s["peak"] * (1 - limits.emergency):
        s["killed"] = True
    for period, limit in [("day", limits.daily), ("week", limits.weekly)]:
        if s["equity"] <= s[period + "_start"] * (1 - limit):
            s[period + "_halt"] = s[period]


def gate(s, p, requested, price, fee, limits):
    """No shorting. Conservative perfect positive correlation across all holdings."""
    eq = mark(s)
    check_breakers(s, limits)
    if not math.isfinite(requested) or not 0 < price < math.inf or not 0 <= fee < 1:
        raise ValueError("invalid order")
    if requested <= 0:
        return max(requested, -p["qty"])
    dd = 1 - eq / s["peak"]
    if s["killed"] or s.get("day_halt") == s["day"] or s.get("week_halt") == s["week"]:
        return 0.0
    room = [
        requested * price,
        s["cash"] / (1 + fee),
        limits.trade * eq / max(0.05, 2 * p["sigma"]),
        limits.asset * eq - p["qty"] * price,
    ]
    gross = sector = crypto = vol = 0.0
    for a in s["positions"].values():
        value = a["qty"] * (price if a is p else a["price"])
        gross += value
        sector += value * (a["sector"] == p["sector"])
        crypto += value * a["crypto"]
        vol += value * a["vol"]
    room.extend(
        [
            limits.gross * eq - gross,
            limits.sector * eq - sector,
            (limits.volatility * eq - vol) / p["vol"],
        ]
    )
    if p["crypto"]:
        room.append(limits.crypto * eq - crypto)
    return max(0.0, min(room) / (price * (1 + fee + abs(price / p["price"] - 1)))) * (
        0.5 if dd >= limits.warning else 1.0
    )


def transition(s, o, status):
    o["status"] = status
    s["events"].append({"timestamp": s["last"], "id": o["id"], "status": status})


def advance(
    s,
    b,
    target,
    *,
    limits=Limits(),
    delay=1,
    cost_mult=1.0,
    annualization=365,
    cash_yield=0.0,
    kind="market",
    trigger=None,
    paper=False,
):
    b.check(paper)
    if s["positions"] and b.symbol not in s["positions"]:
        raise ValueError("single-symbol ledger requires isolated capital")
    if kind not in ("market", "limit", "stop") or (
        kind != "market" and not (trigger and 0 < trigger < math.inf)
    ):
        raise ValueError("order type")
    if target is not None and not 0 <= target <= 1:
        raise ValueError("weight")
    if not (
        0 <= cost_mult <= 100
        and isinstance(delay, int)
        and delay >= 1
        and annualization > 0
        and 0 <= cash_yield <= 1
    ):
        raise ValueError("config")
    ts = b.timestamp.isoformat()
    if s["last"] and ts < s["last"]:
        raise ValueError("late")
    for period, key in [("day", "%Y-%m-%d"), ("week", "%G-%V")]:
        stamp = b.timestamp.strftime(key)
        if stamp != s.get(period):
            s[period] = stamp
            s[period + "_start"] = s["equity"]
    if ts != s["last"] and s["last"]:
        interest = s["cash"] * ((1 + cash_yield) ** (1 / annualization) - 1)
        s["cash"] += interest
        s["income"] += interest
    s["last"] = ts
    p = s["positions"].setdefault(
        b.symbol,
        {
            "qty": 0.0,
            "basis": 0.0,
            "price": b.open,
            "sector": b.sector,
            "crypto": b.crypto,
            "returns": [],
            "vol": 0.5,
            "sigma": 0.025,
            "last": None,
            "volume": 0.0,
            "pending": None,
        },
    )
    if p["last"] == ts or (p["sector"], p["crypto"]) != (b.sector, b.crypto):
        raise ValueError("duplicate or metadata changed")
    if paper and any(
        a["qty"]
        and a is not p
        and (b.timestamp - datetime.fromisoformat(a["last"])).total_seconds() > 300
        for a in s["positions"].values()
    ):
        raise ValueError("stale holding")
    prev = p["price"] / b.split
    p["qty"] *= b.split
    p["basis"] /= b.split
    income = p["qty"] * b.dividend
    s["income"] += income
    s["cash"] += income
    p["price"] = b.open
    eq = mark(s)
    check_breakers(s, limits)
    qty = cost = turnover = realized = price = 0.0
    status = "idle"
    o = p["pending"]
    if o:
        o["remaining"] -= 1
        if o["trigger"]:
            o["trigger"] /= b.split
        if not o["remaining"]:
            p["pending"] = None
            raw = o["target"] * eq / b.open - p["qty"]
            sign = 1 if raw > 0 else -1
            t = o["trigger"]
            base = b.open
            hit = True
            if o["kind"] == "stop":
                hit = b.high >= t if sign > 0 else b.low <= t
                base = max(t, b.open) if sign > 0 else min(t, b.open)
            impact = (0.001 if b.crypto else 0.0004) * cost_mult
            fee = (0.004 if b.crypto else 0.0001) * cost_mult
            if b.ask:
                adverse = (b.ask - b.open if sign > 0 else b.open - b.bid) / b.open
                impact = max(impact, adverse * max(1, cost_mult))
            price = base * (1 + sign * impact)
            if o["kind"] == "limit":
                hit = (
                    b.low * (1 + impact) < t if sign > 0 else b.high * (1 - impact) > t
                )
                price = min(price, t) if sign > 0 else max(price, t)
            approved = (
                gate(s, p, raw, price, fee, limits) if sign == o["direction"] else 0.0
            )
            if not approved:
                transition(s, o, "rejected")
            else:
                o["approved"] = approved
                for event in ["risk approved", "submitted", "acknowledged"]:
                    transition(s, o, event)
                qty = (
                    sign
                    * min(abs(approved), p["volume"] * b.split * limits.participation)
                    if hit
                    else 0.0
                )
                if qty:
                    turnover = abs(qty) * price
                    commission = turnover * fee
                    cost = commission + abs(qty) * min(abs(price - base), base * impact)
                    if qty > 0:
                        p["basis"] = (p["basis"] * p["qty"] + turnover + commission) / (
                            p["qty"] + qty
                        )
                    else:
                        realized = -qty * (price - p["basis"]) - commission
                    p["qty"] += qty
                    if p["qty"] == 0:
                        p["basis"] = 0.0
                    s["cash"] -= qty * price + commission
                    s["realized"] += realized
                    s["costs"] += cost
                    o.update(fill_qty=qty, fill_price=price, cost=cost)
                    transition(
                        s, o, "filled" if qty == approved else "partially filled"
                    )
                if qty != approved:
                    transition(s, o, "canceled")
            status = o["status"]
            s["orders"].append(o)
    p.update(price=b.close, last=ts, volume=b.volume)
    p["returns"] = (p["returns"] + [math.log((b.close + b.dividend) / prev)])[-20:]
    if len(p["returns"]) >= 10:
        p["sigma"] = pstdev(p["returns"])
        p["vol"] = max(0.01, p["sigma"] * math.sqrt(annualization))
    eq = mark(s)
    check_breakers(s, limits)
    if (
        target is not None
        and not p["pending"]
        and (not s["killed"] or target == 0)
        and abs(eq * target - p["qty"] * b.close) > 1e-7
    ):
        p["pending"] = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, b.symbol + ts)),
            "symbol": b.symbol,
            "direction": 1 if eq * target > p["qty"] * b.close else -1,
            "target": float(target),
            "remaining": delay,
            "kind": kind,
            "trigger": trigger,
        }
        transition(s, p["pending"], "created")
    row = {
        "timestamp": ts,
        "symbol": b.symbol,
        "equity": eq,
        "cash": s["cash"],
        "qty": p["qty"],
        "cost": cost,
        "turnover": turnover,
        "exposure": 1 - s["cash"] / eq,
        "realized": realized,
        "fill_qty": qty,
        "fill_price": price if qty else 0.0,
        "status": status,
    }
    s["history"].append(row)
    return row


def simulate(
    bars: pd.DataFrame, targets: pd.Series, *, capital=100000, crypto=True, **options
) -> pd.DataFrame:
    if (
        bars.empty
        or "adjusted" in bars
        or bars.index.has_duplicates
        or not bars.index.is_monotonic_increasing
    ):
        raise ValueError("bars")
    s = initial(capital)
    for r, w in zip(bars.itertuples(), targets.reindex(bars.index)):
        b = Bar(
            r.Index,
            "asset",
            r.open,
            r.high,
            r.low,
            r.close,
            r.volume,
            crypto,
            **{
                k: getattr(r, k)
                for k in ("split", "dividend", "session", "bid", "ask")
                if hasattr(r, k)
            },
        )
        advance(s, b, None if pd.isna(w) else w, **options)
    return pd.DataFrame(s["history"], index=bars.index)


class Paper:
    """Serialized one-account ledger. A retry with an identical bar is a no-op."""

    capabilities = ("market", "stop", "limit", "fractional", "crypto", "equity")

    def __init__(self, path: str, capital=100000, limits=Limits()):
        self.path = str(path)
        self.capital = capital
        self.limits = limits
        self.pg = self.path.startswith(("postgresql://", "postgres://"))
        self.snapshot()

    def _run(self, action):
        if self.pg:
            import psycopg

            db = psycopg.connect(self.path)
        else:
            db = sqlite3.connect(self.path, timeout=10)
        try:
            if self.pg:
                db.execute("SELECT pg_advisory_xact_lock(7712026)")
            else:
                db.execute("BEGIN IMMEDIATE")
            if (
                not self.pg
                or not db.execute(
                    "SELECT to_regclass('public.apex_ledger')"
                ).fetchone()[0]
            ):
                db.execute(
                    "CREATE TABLE IF NOT EXISTS apex_ledger (id integer PRIMARY KEY, body text NOT NULL)"
                )
            row = db.execute("SELECT body FROM apex_ledger WHERE id=1").fetchone()
            s = json.loads(row[0]) if row else initial(self.capital)
            assert_account(s)
            if action:
                action(s)
            assert_account(s)
            if action or not row:
                param = "%s" if self.pg else "?"
                db.execute(
                    "INSERT INTO apex_ledger VALUES (1,"
                    + param
                    + ") ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                    (json.dumps(s, allow_nan=False),),
                )
            db.commit()
            return s
        finally:
            db.close()

    def snapshot(self):
        return self._run(None)

    def kill(self):
        def stop(s):
            s["killed"] = True
            for p in s["positions"].values():
                if p["pending"]:
                    transition(s, p["pending"], "canceled")
                    s["orders"].append(p["pending"])
                    p["pending"] = None
            s["events"].append(
                {
                    "timestamp": datetime.now(UTC).isoformat(),
                    "status": "killed",
                    "id": "system",
                }
            )

        self._run(stop)

    def step(self, bar: Bar, target: float | None, *, kind="market", trigger=None):
        def update(s):
            if s.get("external"):
                raise ValueError("external ledger")
            if s["killed"] and target not in (None, 0):
                raise ValueError("killed")
            key = str((bar, target, kind, trigger))
            if key == s.get("key"):
                return
            advance(
                s,
                bar,
                target,
                limits=self.limits,
                kind=kind,
                trigger=trigger,
                paper=True,
            )
            s["key"] = key

        return self._run(update)


def assert_account(s):
    expected = s["capital"] + s["realized"] + s["income"]
    for p in s["positions"].values():
        if p["qty"] < 0 or p["basis"] < 0:
            raise ValueError("invalid position")
        expected += p["qty"] * (p["price"] - p["basis"])
    if (
        s["cash"] < -1e-8
        or not math.isclose(expected, s["equity"], abs_tol=1e-7)
        or not math.isclose(
            expected,
            s["cash"] + sum(a["qty"] * a["price"] for a in s["positions"].values()),
            abs_tol=1e-7,
        )
    ):
        raise ValueError("reconciliation failed")


class AlpacaPaper(Paper):
    """Dedicated paper account. One outstanding day limit at a time, whole ETF shares.
    Unknown outcomes stay reserved until a terminal status and account match.
    """

    capabilities = ("limit", "day", "whole shares", "equity")

    def step(self, *args, **kwargs):
        raise ValueError("use submit")

    def _request(self, method, path, body=None):
        import httpx

        headers = {
            "APCA-API-KEY-ID": os.environ["ALPACA_PAPER_KEY"],
            "APCA-API-SECRET-KEY": os.environ["ALPACA_PAPER_SECRET"],
        }
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=5) as client:
            response = client.request(
                method,
                "https://paper-api.alpaca.markets/v2/" + path,
                json=body,
                headers=headers,
            )
            response.raise_for_status()
            return response.json() if response.content else None

    def kill(self):
        super().kill()
        order = self.snapshot().get("reserved")
        if order:
            current = self._request(
                "GET", "orders:by_client_order_id?client_order_id=" + order["id"]
            )
            if current["client_order_id"] != order["id"]:
                raise ValueError("broker mismatch")
            if current["status"] not in ("filled", "expired", "canceled", "rejected"):
                self._request("DELETE", "orders/" + str(uuid.UUID(current["id"])))
            self.reconcile()

    def reconcile(self):
        def sync(s):
            if s["history"]:
                raise ValueError("requires dedicated external ledger")
            s["external"] = True
            o = s.get("reserved")
            if o:
                result = self._request(
                    "GET", "orders:by_client_order_id?client_order_id=" + o["id"]
                )
                if (
                    result["client_order_id"] != o["id"]
                    or result["symbol"] != o["symbol"]
                    or result["side"] != o["side"]
                ):
                    raise ValueError("broker mismatch")
                status = result["status"]
                if status not in ("filled", "canceled", "rejected", "expired"):
                    transition(
                        s,
                        o,
                        "partially filled"
                        if status == "partially_filled"
                        else "acknowledged",
                    )
                    return
                q = float(result["filled_qty"])
                if not 0 <= q <= o["qty"]:
                    raise ValueError("fill")
                p = s["positions"][o["symbol"]]
                if q:
                    price = float(result["filled_avg_price"])
                    if not 0 < price < math.inf:
                        raise ValueError("price")
                    if o["side"] == "buy":
                        p["basis"] = (p["basis"] * p["qty"] + q * price) / (
                            p["qty"] + q
                        )
                    else:
                        s["realized"] += q * (price - p["basis"])
                        q = -q
                    s["cash"] -= price * q
                    p["qty"] += q
                    o.update(fill_qty=q, fill_price=price)
                transition(s, o, status)
                s["orders"].append(o)
                s["reserved"] = None
            if self._request("GET", "orders?status=open"):
                raise ValueError("untracked order")
            remote = self._request("GET", "account")
            if remote.get("trading_blocked") or not math.isclose(
                float(remote["cash"]), s["cash"], abs_tol=0.005, rel_tol=0
            ):
                raise ValueError("broker cash mismatch")
            holdings = {
                a["symbol"]: float(a["qty"]) for a in self._request("GET", "positions")
            }
            if holdings != {k: v["qty"] for k, v in s["positions"].items() if v["qty"]}:
                raise ValueError("broker holdings mismatch")
            mark(s)

        return self._run(sync)

    def submit(self, bar: Bar, target: float):
        if (
            bar.crypto
            or bar.split != 1
            or bar.dividend
            or not self._request("GET", "clock")["is_open"]
        ):
            raise ValueError("unsupported asset or session")
        self.reconcile()

        def reserve(s):
            if (
                s.get("reserved")
                or (s["killed"] and target != 0)
                or any(k != bar.symbol and v["qty"] for k, v in s["positions"].items())
            ):
                raise ValueError("locked")
            advance(s, bar, target, paper=True, limits=self.limits)
            s["history"].clear()
            p = s["positions"][bar.symbol]
            o = p["pending"]
            if not o:
                raise ValueError("no order")
            p["pending"] = None
            price = round(bar.close, 2)
            if price <= 0:
                raise ValueError("limit")
            q = math.trunc(
                gate(
                    s,
                    p,
                    target * s["equity"] / price - p["qty"],
                    price,
                    0.001,
                    self.limits,
                )
            )
            if not q or abs(q) > bar.volume * self.limits.participation:
                raise ValueError("risk or liquidity")
            o.update(
                side="buy" if q > 0 else "sell", qty=abs(q), kind="limit", trigger=price
            )
            transition(s, o, "risk approved")
            transition(s, o, "unknown")
            s["reserved"] = o

        reserved = self._run(reserve)["reserved"]

        def send(s):
            if s["killed"] and reserved["side"] != "sell":
                raise ValueError("killed")
            bar.check(True)
            o = s["reserved"]
            if o != reserved:
                raise ValueError("reservation changed")
            self._request(
                "POST",
                "orders",
                {
                    "symbol": o["symbol"],
                    "qty": str(o["qty"]),
                    "side": o["side"],
                    "type": "limit",
                    "time_in_force": "day",
                    "limit_price": str(o["trigger"]),
                    "client_order_id": o["id"],
                },
            )
            transition(s, o, "submitted")

        return self._run(send)
