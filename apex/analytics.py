"""Return statistics in fractions. Trades are flat-to-flat episodes."""

import numpy as np
import pandas as pd


def ratio(x: float, y: float):
    return float(x / y) if y > 1e-12 else None


def bootstrap(excess, trials: int, block=21, draws=20000):
    """Circular block percentile interval, family-wise two-sided coverage."""
    x = np.asarray(excess, float)
    if len(x) < block * 3 or not np.isfinite(x).all() or trials < 1:
        raise ValueError("Insufficient finite samples or invalid family")
    rng = np.random.default_rng(732)
    means = []
    for _ in range(0, draws, 200):
        starts = rng.integers(len(x), size=(200, (len(x) + block - 1) // block, 1))
        idx = ((starts + np.arange(block)) % len(x)).reshape(200, -1)[:, : len(x)]
        means.extend(x[idx].mean(axis=1))
    a = 0.025 / trials
    return np.quantile(means[:draws], [a, 1 - a]).tolist()


def episodes(frame, capital):
    last = capital
    pnl = []
    holding = False
    for row in frame.itertuples():
        if row.qty > 1e-10:
            holding = True
        elif holding:
            pnl.append(row.cash - last)
            holding = False
        if not holding:
            last = row.cash
    return np.asarray(pnl)


def metrics(f: pd.DataFrame, benchmark: pd.Series, capital=100000, annual=365):
    if not f.index.equals(benchmark.index) or len(f) < 2 or capital <= 0 or annual <= 0:
        raise ValueError("Misaligned benchmark or invalid inputs")
    e = f.equity.to_numpy(float)
    b = benchmark.to_numpy(float)
    if not np.isfinite([e, b]).all() or min(e.min(), b.min()) <= 0:
        raise ValueError("Invalid NAV")
    r = np.diff(np.r_[capital, e]) / np.r_[capital, e[:-1]]
    rb = np.diff(np.r_[capital, b]) / np.r_[capital, b[:-1]]
    dd = 1 - e / np.maximum.accumulate(np.r_[capital, e])[1:]
    duration = np.arange(1, len(e) + 1)
    duration -= np.maximum.accumulate(np.where(dd <= 1e-12, duration, 0))
    growth = (e[-1] / capital) ** (annual / len(e)) - 1
    vol = r.std(ddof=1) * np.sqrt(annual)
    beta = ratio(np.cov(r, rb)[0, 1], rb.var(ddof=1))
    t = episodes(f, capital)
    wins = t[t > 0]
    losses = t[t < 0]
    var = np.quantile(r, 0.05)
    return dict(
        total=e[-1] / capital - 1,
        cagr=growth,
        volatility=vol,
        sharpe=ratio(r.mean() * annual, vol),
        sortino=ratio(
            r.mean() * np.sqrt(annual), np.sqrt(np.mean(np.minimum(r, 0) ** 2))
        ),
        drawdown=dd.max(),
        underwater_bars=int(duration.max()),
        calmar=ratio(growth, dd.max()),
        trades=len(t),
        profit_factor=ratio(wins.sum(), -losses.sum()),
        win_rate=ratio(len(wins), len(t)),
        average_win=ratio(wins.sum(), len(wins)),
        average_loss=ratio(losses.sum(), len(losses)),
        expectancy=ratio(t.sum(), len(t)),
        turnover=f.turnover.sum() / e.mean(),
        cost=f.cost.sum(),
        exposure=f.exposure.mean(),
        excess=(e[-1] - b[-1]) / capital,
        beta=beta,
        alpha=None if beta is None else annual * (r.mean() - beta * rb.mean()),
        var95=-var,
        expected_shortfall=-r[r <= var].mean(),
    )


def screening(bars, weight, fee=0.005, delay=1):
    """Approximate open-to-open rebalanced return, marked at final close."""
    if (
        delay < 1
        or fee < 0
        or not bars.index.equals(weight.index)
        or not weight.between(0, 1).all()
    ):
        raise ValueError("Invalid weights or timing")
    w = weight.shift(delay, fill_value=0.0)
    move = bars.open.shift(-1, fill_value=bars.close.iloc[-1]) / bars.open - 1
    return w * move - fee * (w - w.shift(fill_value=0.0)).abs()
