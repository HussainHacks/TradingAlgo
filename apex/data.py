"""Completed bars. Time ranges refer to completion times, inclusive at both ends."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import time
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol
from uuid import uuid4

import duckdb
import numpy as np
import pandas as pd
import requests

FIELDS = ["open", "high", "low", "close", "volume"]
STEP = {"1d": pd.Timedelta(days=1), "1h": pd.Timedelta(hours=1)}


def utc(value) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    if pd.isna(ts) or ts.tz is None:
        raise ValueError("explicit timezone required")
    return ts.tz_convert("UTC")


@dataclass(frozen=True)
class Asset:
    symbol: str
    quote: str = "USDT"
    calendar: str = "24/7"
    listed: str | None = None
    delisted: str | None = None

    def __post_init__(self):
        if not re.fullmatch("[A-Z0-9.-]{1,30}", self.symbol) or self.symbol.startswith(
            "."
        ):
            raise ValueError("invalid symbol")
        if self.calendar not in {"24/7", "XNYS"}:
            raise ValueError("unsupported calendar")

    def eligible(self, when) -> bool:
        t = utc(when)
        return (self.listed is None or t >= utc(self.listed)) and (
            self.delisted is None or t < utc(self.delisted)
        )


def grid(asset: Asset, freq: str, first, last) -> pd.DatetimeIndex:
    a, b = utc(first), utc(last)
    if freq not in {"1d", "1h"} or a > b:
        raise ValueError("invalid interval")
    if asset.calendar == "24/7":
        index = pd.date_range(a.ceil(freq), b, freq=freq)
    else:
        import exchange_calendars as xc

        schedule = xc.get_calendar("XNYS").schedule.loc[a.date() : b.date()]
        values = []
        for op, cl in zip(schedule.open, schedule.close):
            if freq == "1h":
                values.extend(
                    pd.date_range(
                        op + pd.Timedelta(hours=1), cl, freq="h", inclusive="left"
                    )
                )
            values.append(cl)
        index = pd.DatetimeIndex(values, tz="UTC")
    return pd.DatetimeIndex(
        [t for t in index if a <= t <= b and asset.eligible(t)], tz="UTC"
    )


def validate(
    frame: pd.DataFrame,
    asset: Asset,
    freq: str,
    first=None,
    last=None,
    now=None,
    max_age=None,
    max_log_move: float = 0.8,
) -> pd.DataFrame:
    if (
        frame.empty
        or not isinstance(frame.index, pd.DatetimeIndex)
        or frame.index.tz is None
    ):
        raise ValueError("nonempty timezone-aware bars required")
    if not frame.columns.is_unique or not set(FIELDS) <= set(frame.columns):
        raise ValueError("invalid columns")
    f = frame.copy()
    f.index = f.index.tz_convert("UTC").as_unit("ns")
    if not f.index.is_unique or not f.index.is_monotonic_increasing:
        raise ValueError("duplicate or unordered")
    expected = grid(
        asset,
        freq,
        f.index[0] if first is None else first,
        f.index[-1] if last is None else last,
    )
    if not f.index.equals(expected):
        raise ValueError("missing or off-session bars")
    current = utc(now) if now is not None else pd.Timestamp.now(tz="UTC")
    if f.index[-1] > current or (
        max_age is not None and current - f.index[-1] > pd.Timedelta(max_age)
    ):
        raise ValueError("future or stale")
    cols = FIELDS + [k for k in ("bid", "ask", "split", "dividend") if k in f]
    if not np.isfinite(f[cols].to_numpy(dtype=float)).all():
        raise ValueError("nonfinite values")
    if (
        (f.low <= 0)
        | (f.volume < 0)
        | (f.low > f[["open", "close"]].min(axis=1))
        | (f.high < f[["open", "close"]].max(axis=1))
    ).any():
        raise ValueError("invalid OHLCV")
    if ("ask" in f or "bid" in f) and (
        not {"bid", "ask"} <= set(f) or ((f.bid <= 0) | (f.bid > f.ask)).any()
    ):
        raise ValueError("invalid quotes")
    if ("split" in f and (f.split <= 0).any()) or (
        "dividend" in f and (f.dividend < 0).any()
    ):
        raise ValueError("invalid corporate action")
    if (np.log(total_return_index(f)).diff().abs() > max_log_move).any():
        raise ValueError("outlier requires review")
    return f


def total_return_index(f: pd.DataFrame) -> pd.Series:
    """Raw prices only. Splits before ex-dividend, cash per post-split share."""
    factor = (f.close + f.get("dividend", 0)) * f.get("split", 1) / f.close.shift()
    return (
        factor.iloc[1:]
        .cumprod()
        .reindex(f.index, fill_value=1.0)
        .rename("research_index")
    )


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def preserve(file: Path, blob: bytes) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with file.open("xb") as stream:
            stream.write(blob)
    except FileExistsError:
        if file.read_bytes() != blob:
            raise ValueError("immutable file mismatch")


def save(
    root: Path, frame: pd.DataFrame, asset: Asset, freq: str, sources: list[str]
) -> str:
    f = validate(frame, asset, freq)
    payload = f.to_parquet()
    manifest = json.dumps(
        {
            "asset": asdict(asset),
            "freq": freq,
            "sources": sources,
            "sha256": digest(payload),
        },
        sort_keys=True,
    ).encode()
    version = digest(manifest)
    preserve(root / "versions" / (version + ".parquet"), payload)
    preserve(root / "versions" / (version + ".json"), manifest)
    temp = root / (uuid4().hex + ".tmp")
    temp.write_bytes(payload)
    suffix = ".parquet" if freq == "1d" else f".{freq}.parquet"
    temp.replace(root / (asset.symbol + suffix))
    return version


def read(root: Path, version: str) -> pd.DataFrame:
    if not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("invalid version")
    path = root / "versions" / version
    meta = path.with_suffix(".json").read_bytes()
    file = path.with_suffix(".parquet")
    if (
        digest(meta) != version
        or digest(file.read_bytes()) != json.loads(meta)["sha256"]
    ):
        raise ValueError("checksum failure")
    with duckdb.connect() as db:
        f = db.read_parquet(str(file)).df()
    result = f.set_index(f.columns[-1])
    # DuckDB may expose UTC nanoseconds as timezone-naive TIMESTAMP_NS.
    result.index = pd.to_datetime(result.index, utc=True).as_unit("ns")
    return result


class Provider(Protocol):
    def bars(self, asset: Asset, freq: str, first, last) -> pd.DataFrame: ...


def download(url: str) -> bytes:
    for attempt in range(4):
        time.sleep(0.2)
        try:
            response = requests.get(url, timeout=20, allow_redirects=False)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == 3:
                raise
            time.sleep(2**attempt)
            continue
        if response.status_code == 200:
            return response.content
        if response.status_code not in {429, 500, 502, 503, 504}:
            raise ValueError(f"archive HTTP {response.status_code}")
        delay = int(response.headers.get("Retry-After", "0"))
        if delay > 60:
            raise RuntimeError("retry later")
        time.sleep(max(delay, 2**attempt))
    raise RuntimeError("archive unavailable")


@dataclass
class Archive:
    root: Path

    def month(self, symbol: str, freq: str, month: str) -> tuple[pd.DataFrame, str]:
        name = f"{symbol}-{freq}-{month}.zip"
        raw = self.root / "raw"
        log = raw / "log.txt"
        cache = (
            dict(line.split() for line in log.read_text().splitlines())
            if log.exists()
            else {}
        )
        sha = cache.get(name)
        url = f"https://data.binance.vision/data/spot/monthly/klines/{symbol}/{freq}/{name}"
        if not sha:
            sha = download(url + ".CHECKSUM").decode().split()[0]
        if not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("invalid checksum")
        file = raw / (sha + ".zip")
        payload = file.read_bytes() if file.exists() else download(url)
        if digest(payload) != sha:
            raise ValueError("archive checksum failure")
        preserve(file, payload)
        if name not in cache:
            with log.open("a") as stream:
                stream.write(f"{name} {sha}\n")
        with (
            zipfile.ZipFile(io.BytesIO(payload)) as z,
            z.open(name[:-4] + ".csv") as stream,
        ):
            frame = pd.read_csv(stream, header=None, usecols=range(6))
        frame.columns = ["start", *FIELDS]
        unit = "ms" if month < "2025-01" else "us"
        frame.index = (
            pd.to_datetime(frame.pop("start"), utc=True, unit=unit) + STEP[freq]
        )
        frame.index.name = "timestamp"
        return frame, sha

    def bars(self, asset: Asset, freq: str, first, last) -> pd.DataFrame:
        if (
            asset.symbol not in {"BTCUSDT", "ETHUSDT"}
            or asset.calendar != "24/7"
            or asset.quote != "USDT"
        ):
            raise ValueError("unsupported instrument")
        expected = grid(asset, freq, first, last)
        if expected.empty:
            raise ValueError("no intervals")
        months = (expected - STEP[freq]).strftime("%Y-%m").unique()
        parts, hashes = zip(*(self.month(asset.symbol, freq, m) for m in months))
        f = pd.concat(parts).loc[utc(first) : utc(last)]
        f = validate(f, asset, freq, first, last)
        f.attrs["sources"] = list(hashes)
        return f


class Kraken:
    """Public Kraken spot data only. Require distinct USD symbols from the USDT archive."""

    @staticmethod
    def pair(asset: Asset) -> str:
        if (
            asset.calendar != "24/7"
            or asset.quote != "USD"
            or asset.symbol not in {"BTCUSD", "ETHUSD"}
        ):
            raise ValueError("unsupported Kraken pair")
        return asset.symbol[:3] + "/USD"

    @staticmethod
    def normalize(rows, freq: str) -> pd.DataFrame:
        frame = pd.DataFrame(rows, columns=["start", *FIELDS])
        frame.index = (
            pd.to_datetime(frame.pop("start"), unit="ms", utc=True) + STEP[freq]
        )
        frame.index.name = "timestamp"
        return frame

    def bars(self, asset: Asset, freq: str, first, last) -> pd.DataFrame:
        import ccxt

        pair = self.pair(asset)
        if len(grid(asset, freq, first, last)) not in range(1, 720):
            raise ValueError("Kraken history limited to 719 completed bars")
        client = ccxt.kraken({"enableRateLimit": True})
        for attempt in range(4):
            try:
                rows = client.fetch_ohlcv(
                    pair, freq, int((utc(first) - STEP[freq]).timestamp() * 1000)
                )
                break
            except ccxt.NetworkError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
        f = self.normalize(rows, freq).loc[utc(first) : utc(last)]
        return validate(f, asset, freq, first, last)

    async def stream(self, asset: Asset, freq: str):
        import ccxt.pro

        pair = self.pair(asset)
        client = ccxt.pro.kraken({"newUpdates": False, "enableRateLimit": True})
        previous = None
        try:
            while True:
                rows = await client.watch_ohlcv(pair, freq)
                frame = self.normalize(rows, freq)
                # Wait for the next interval as evidence of closure.
                for ts in frame.index[:-1]:
                    if previous is None and ts != frame.index[-2]:
                        continue
                    if previous is None or ts > previous:
                        first = ts if previous is None else previous + STEP[freq]
                        yield validate(
                            frame.loc[[ts]], asset, freq, first, ts, max_age=STEP[freq]
                        )
                        previous = ts
        finally:
            await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol", choices=["BTCUSDT", "ETHUSDT"])
    parser.add_argument("--root", type=Path, default=Path(".local"))
    parser.add_argument("--freq", choices=["1h", "1d"], default="1d")
    args = parser.parse_args()
    asset = Asset(args.symbol)
    first = pd.Timestamp("2020-01-01", tz="UTC") + STEP[args.freq]
    bars = Archive(args.root).bars(asset, args.freq, first, "2024-01-01T00:00Z")
    print(
        args.symbol,
        len(bars),
        save(args.root, bars, asset, args.freq, bars.attrs["sources"]),
    )
