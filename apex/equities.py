"""Daily ETF loader. Corporate actions must be verified separately."""

import os
import time
from pathlib import Path
import pandas as pd
import requests

from .data import Asset, grid, validate, digest, preserve, save, total_return_index

URL = "https://data.alpaca.markets/v2/stocks/bars"


def download_etf(
    symbol: str, start: str, end: str, actions: pd.DataFrame, root=Path(".local")
):
    """Inclusive US dates. Actions require explicit ratios and amounts on every session."""
    if symbol not in ("SPY", "QQQ", "IWM"):
        raise ValueError("Unregistered ETF")
    asset = Asset(symbol, "USD", "XNYS")
    first = pd.Timestamp(start, tz="America/New_York").normalize()
    stop = pd.Timestamp(end, tz="America/New_York").normalize() + pd.DateOffset(days=1)
    if stop > pd.Timestamp("2024-01-01", tz="America/New_York"):
        raise ValueError("Development history only")
    sessions = grid(asset, "1d", first, stop)
    if (
        sessions.empty
        or not actions.index.equals(sessions)
        or set(actions.columns) != {"split", "dividend"}
    ):
        raise ValueError("Require verified actions for all closes")
    headers = {
        "APCA-API-KEY-ID": os.environ["ALPACA_PAPER_KEY"],
        "APCA-API-SECRET-KEY": os.environ["ALPACA_PAPER_SECRET"],
    }
    params = dict(
        symbols=symbol,
        timeframe="1Day",
        start=first.isoformat(),
        end=(stop - pd.Timedelta(seconds=1)).isoformat(),
        adjustment="raw",
        feed="iex",
        limit=10000,
    )
    rows = []
    hashes = []
    while True:
        for attempt in range(4):
            time.sleep(0.35)
            try:
                response = requests.get(
                    URL,
                    params=params,
                    headers=headers,
                    timeout=20,
                    allow_redirects=False,
                )
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
                continue
            if response.status_code == 200:
                break
            if response.status_code not in (429, 500, 502, 503, 504):
                raise ValueError("ETF provider refused request")
            time.sleep(max(2**attempt, int(response.headers.get("Retry-After", "0"))))
        else:
            raise TimeoutError("ETF data unavailable")
        sha = digest(response.content)
        if sha in hashes or len(hashes) >= 100:
            raise ValueError("Pagination error")
        preserve(root / "raw" / (sha + ".json"), response.content)
        hashes.append(sha)
        page = response.json()
        rows.extend(page["bars"].get(symbol, []))
        if not page.get("next_page_token"):
            break
        params["page_token"] = page["next_page_token"]
    raw = pd.DataFrame(rows)
    if len(raw) != len(sessions) or list(
        pd.to_datetime(raw.t, utc=True).dt.tz_convert("America/New_York").dt.date
    ) != list(sessions.tz_convert("America/New_York").date):
        raise ValueError("Session mismatch")
    raw.index = sessions
    frame = raw[["o", "h", "l", "c", "v"]].copy()
    frame.columns = ["open", "high", "low", "close", "volume"]
    frame = validate(frame.join(actions), asset, "1d")
    return save(root, frame, asset, "1d", hashes)


def research_prices(raw: pd.DataFrame):
    """Causal total-return scaling for indicators. Never pass this frame to execution."""
    scaled = raw[["open", "high", "low", "close", "volume"]].copy()
    cols = ["open", "high", "low", "close"]
    scaled[cols] = scaled[cols].mul(
        total_return_index(raw) * raw.close.iloc[0] / raw.close, axis=0
    )
    scaled["adjusted"] = True
    return scaled
