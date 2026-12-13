"""Offline development study. No fetching, promotion or broker access."""

from pathlib import Path
import argparse
import hashlib
import io
import json
import uuid
from datetime import datetime, timezone
import pandas as pd
import numpy as np
from .analytics import metrics, screening, bootstrap
from .engine import simulate
from .quant import research
from .data import Asset, validate

ROOT = Path(".local")
SYMBOLS = ("BTCUSDT", "ETHUSDT")
SCENARIOS = ("base", "double", "five", "delay", "thin", "gap", "shock", "size")
CAPITAL = 100000.0


def read(symbol):
    if symbol not in SYMBOLS:
        raise ValueError("Unknown dataset")
    path = ROOT / (symbol + ".parquet")
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    b = validate(pd.read_parquet(io.BytesIO(payload)), Asset(symbol), "1d")
    if (
        str(b.index.tz) != "UTC"
        or not b.index.is_monotonic_increasing
        or not (b.index.to_series().diff().iloc[1:] == pd.Timedelta(days=1)).all()
    ):
        raise ValueError("Require contiguous UTC daily data")
    if len(b) < 650 or b.index[-1] > pd.Timestamp("2024-01-01", tz="UTC"):
        raise ValueError("Outside development protocol")
    if "available_at" in b and (b.available_at > b.index).any():
        raise ValueError("Delayed feed requires explicit realignment")
    return b, digest


def scenario(b, name):
    b = b.copy()
    if name == "thin":
        b["volume"] = b.volume * 1e-6
    if name in ("gap", "shock"):
        # Unanticipated permanent repricing or alternating weekly dislocations.
        i = np.arange(len(b))
        factor = (
            np.where(i >= 504 + (len(b) - 504) // 2, 0.65, 1.0)
            if name == "gap"
            else np.where((i // 7) % 2, 0.85, 1.0)
        )
        cols = ["open", "high", "low", "close"]
        b[cols] = b[cols].mul(factor, axis=0)
    return b


def run(symbol, strategy):
    if strategy not in ("trend", "reversion"):
        raise ValueError("Unregistered rule")
    b, digest = read(symbol)
    f = research(b)
    start = 504
    v = b.iloc[start:]
    # Static passive with same initial one-way friction. No terminal liquidation.
    passive = CAPITAL * v.close / (v.open.iloc[0] * 1.001 * 1.004)
    trend = (f.ema20 > f.ema50).astype(float).iloc[start:] * 0.095
    baseline = simulate(v, trend)
    results = []
    for name in SCENARIOS:
        path = scenario(b, name)
        w = research(path)[strategy].iloc[start:] * (0.08 if name == "size" else 0.095)
        if w.isna().any():
            raise ValueError("Missing target")
        bars = path.iloc[start:]
        frame = simulate(
            bars,
            w,
            cost_mult={"double": 2, "five": 5}.get(name, 1),
            delay=2 if name == "delay" else 1,
        )
        m = {"double": 2, "five": 5}.get(name, 1)
        bench = (
            CAPITAL
            * bars.close
            / (bars.open.iloc[0] * (1 + 0.001 * m) * (1 + 0.004 * m))
        )
        results.append(dict(scenario=name, **metrics(frame, bench)))
        if name == "base":
            base = frame
            screen = screening(v, w)
    r = base.equity.pct_change().fillna(base.equity.iloc[0] / CAPITAL - 1)
    rb = passive.pct_change().fillna(passive.iloc[0] / CAPITAL - 1)
    # Ex post descriptive comparator only. Do not trade the fitted scaling.
    scale = min(1.0, r.std() / rb.std()) if rb.std() > 0 else 0.0
    matched = CAPITAL * (1 + scale * rb).cumprod()
    curves = pd.DataFrame(
        dict(
            equity=base.equity,
            passive=passive,
            matched=matched,
            simple=baseline.equity,
            cash=CAPITAL,
            drawdown=base.equity / base.equity.cummax().clip(lower=CAPITAL) - 1,
        )
    )
    curves["date"] = curves.index.strftime("%Y-%m-%d")
    folds = []
    for ix in np.array_split(np.arange(len(v)), len(v) // 126):
        folds.append(
            dict(
                start=curves.date.iloc[ix[0]],
                end=curves.date.iloc[ix[-1]],
                prior_bars=int(start + ix[0]),
                total=float((1 + r.iloc[ix]).prod() - 1),
                passive=float((1 + rb.iloc[ix]).prod() - 1),
                cost=base.cost.iloc[ix].sum(),
            )
        )
    last = f.iloc[-1]
    return dict(
        symbol=symbol,
        strategy=strategy,
        dataset=digest,
        capital=CAPITAL,
        results=results,
        folds=folds,
        curve=curves.round(6).to_dict("records"),
        market=dict(
            close=last.close,
            date=curves.date.iloc[-1],
            volume=last.volume,
            regime=last.regime,
            confidence=last.confidence,
            probabilities={k[2:]: last[k] for k in f if k.startswith("p_")},
        ),
        screening_total=(1 + screen).prod() - 1,
        screening_difference=(1 + screen).prod() - 1 - results[0]["total"],
        cash_interval=bootstrap(r, 128),
        matched_interval=bootstrap(r - rb * scale, 128),
        decision="Blocked • development evidence only",
    )


def execute(symbol, strategy):
    folder = ROOT / "runs"
    folder.mkdir(exist_ok=True, parents=True)
    key = uuid.uuid4().hex
    path = folder / (key + ".json")
    record = dict(
        id=key,
        created=datetime.now(timezone.utc).isoformat(),
        symbol=symbol,
        strategy=strategy,
        status="started",
        source=hashlib.sha256(
            b"".join(
                p.read_bytes() for p in sorted(Path(__file__).parent.rglob("*.py"))
            )
        ).hexdigest(),
    )
    path.write_text(json.dumps(record))
    try:
        record.update(run(symbol, strategy), status="complete")
        payload = json.dumps(record, allow_nan=False)
        path.with_suffix(".tmp").write_text(payload, encoding="utf8")
        path.with_suffix(".tmp").replace(path)
        return record
    except Exception as exc:
        path.write_text(
            json.dumps(
                dict(
                    id=key,
                    status="failed",
                    symbol=symbol,
                    strategy=strategy,
                    source=record["source"],
                    created=record["created"],
                    error=type(exc).__name__,
                )
            )
        )
        raise


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("symbol", choices=SYMBOLS)
    p.add_argument("strategy", choices=["trend", "reversion"])
    a = p.parse_args()
    result = execute(a.symbol, a.strategy)
    print(result["id"], result["results"][0])
