"""Causal daily or hourly research. Signals never authorize orders."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

STATES = ["bullish", "bearish", "sideways", "high_volatility"]


def features(bars: pd.DataFrame) -> pd.DataFrame:
    i = bars.index
    if (
        not isinstance(i, pd.DatetimeIndex)
        or str(i.tz) != "UTC"
        or not i.is_monotonic_increasing
        or i.has_duplicates
    ):
        raise ValueError("expected unique, ordered UTC bar completions")
    f = bars.copy()
    f["observed_at"] = i
    a = pd.to_datetime(f.get("available_at", i), utc=True)
    if a.isna().any() or (a < i).any():
        raise ValueError("invalid availability")
    f["available_at"] = pd.Series(a, index=i).cummax()
    x = f[["open", "high", "low", "close", "volume"]].astype(float)
    if (
        not np.isfinite(x).all().all()
        or (x.iloc[:, :4] <= 0).any().any()
        or (x.volume < 0).any()
    ):
        raise ValueError("missing or invalid bar")
    c, h, l = x.close, x.high, x.low
    r = f["log_return"] = np.log(c).diff()
    for n in (20, 50, 200):
        f[f"sma{n}"] = c.rolling(n).mean()
        f[f"ema{n}"] = c.ewm(span=n, adjust=False, min_periods=n).mean()

    def smooth(s):
        return s.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()

    d = c.diff()
    gain, loss = smooth(d.clip(lower=0)), smooth(-d.clip(upper=0))
    f["rsi"] = (100 * gain / (gain + loss)).mask(gain + loss == 0, 50)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(
        axis=1
    )
    f["atr"] = smooth(tr)
    up, down = h.diff(), -l.diff()
    p, m = (
        smooth(up.where((up > down) & (up > 0), 0)),
        smooth(down.where((down > up) & (down > 0), 0)),
    )
    f["adx"] = smooth((100 * (p - m).abs() / (p + m)).mask(p + m == 0, 0))
    std = c.rolling(20).std()
    f["lower"], f["upper"] = f.sma20 - 2 * std, f.sma20 + 2 * std
    f["z"] = ((c - f.sma20) / std).mask(std == 0, 0)
    f["vol"] = r.rolling(20).std()
    f["realized"] = np.sqrt((r * r).rolling(20).sum())
    f["roc"] = c.pct_change(20)
    v = x.volume.rolling(20)
    f["volume_z"] = ((x.volume - v.mean()) / v.std()).mask(v.std() == 0, 0)
    f["drawdown"] = c / c.cummax() - 1

    def score(n):
        w = r.rolling(n)
        return (w.sum() / (w.std() * np.sqrt(n))).mask(w.std() == 0, 0)

    f["momentum"] = (score(63) + score(126)) / 2
    return f


def research(bars: pd.DataFrame) -> pd.DataFrame:
    f = features(bars)
    shock = f.vol > 1.5 * f.vol.rolling(100).median()
    sign = np.sign(f.ema20 - f.ema50)
    strength = (f.adx / 40).clip(0, 1)
    valid = f.ema200.notna()
    side = (1 - strength).where(sign != 0, 1)
    probs = pd.DataFrame(
        {
            "bullish": strength.where(sign > 0, 0),
            "bearish": strength.where(sign < 0, 0),
            "sideways": side,
            "high_volatility": shock.astype(float),
        },
        index=f.index,
    )
    probs.loc[shock, STATES[:3]] = 0
    probs.loc[~valid] = 0.25
    f["regime"] = probs.idxmax(axis=1).where(valid, "unknown")
    f["confidence"] = probs.max(axis=1)
    f["transition"] = f.regime.ne(f.regime.shift())
    f["regime_version"] = "rules-1"
    f = f.join(probs.add_prefix("p_"))
    trend, rev = [], []
    peak = 0
    reverting = False
    for b in f.itertuples():
        if b.regime == "bullish" and b.close > b.ema200 and b.adx >= 20:
            peak = max(peak, b.close)
            if b.close <= peak - 3 * b.atr:
                peak = 0
        else:
            peak = 0
        reverting = b.regime == "sideways" and (b.z < -2 or (reverting and b.z < 0))
        trend.append(int(peak > 0))
        rev.append(int(reverting))
    return f.assign(trend=trend, reversion=rev)


@dataclass(frozen=True)
class Signal:
    strategy: str
    asset: str
    decision: pd.Timestamp
    target: float
    confidence: float | None
    expected_bars: int
    cost_bps: float
    risk: dict
    rationale: str
    version: str = "1"


def signals(bars: pd.DataFrame, asset: str, cost_bps: float = 50) -> list[Signal]:
    b = research(bars).iloc[-1]
    return [
        Signal(
            k,
            asset,
            b.available_at,
            b[k],
            None,
            n,
            cost_bps,
            {"atr": b.atr, "vol": b.vol, "regime": b.regime},
            f"{b.regime}, {reason}, target {b[k]}",
        )
        for k, n, reason in [
            ("trend", 50, f"ADX {b.adx:.1f}, EMA and trailing ATR filter"),
            ("reversion", 10, f"z {b.z:.2f}, sideways filter"),
        ]
    ]


def cross_section(closes: pd.DataFrame, membership: pd.DataFrame) -> tuple:
    """Synchronous completed observations and lag-safe membership only."""
    r = np.log(closes).diff()
    eligible = membership.reindex_like(closes).eq(True)
    scores = (
        sum(
            r.rolling(n).mean() / r.rolling(n).std().replace(0, np.nan) * np.sqrt(n)
            for n in (63, 126)
        )
        / 2
    )
    scores = scores.where(eligible & (scores > 0))
    top = scores.rank(axis=1, ascending=False, method="first") <= 3
    weights = pd.Series(0.0, index=closes.columns)
    rows = []
    for j in range(len(top)):
        weights = weights.where(eligible.iloc[j] & closes.iloc[j].notna(), 0)
        if j >= 126 and j % 21 == 0:
            target = top.iloc[j].astype(float) * 0.1
            delta = target - weights
            weights = weights + delta * (0.2 / max(0.2, delta.abs().sum()))
        rows.append(weights)
    breadth = (r > 0).where(eligible & r.notna()).mean(axis=1)
    return pd.DataFrame(rows, index=r.index), breadth, r.rolling(63).corr()


def spread(closes: pd.DataFrame) -> pd.DataFrame:
    """Diagnostic only, with a random-walk intercept and Kalman hedge."""
    from statsmodels.tsa.stattools import coint

    y, x = np.log(closes).to_numpy().T
    rows = []
    state = np.zeros(2)
    cov = np.eye(2) * 100
    for j, (a, b) in enumerate(zip(y, x)):
        h = np.array([1.0, b])
        cov += 1e-5 * np.eye(2)
        k = cov @ h / (h @ cov @ h + 0.001)
        state += k * (a - h @ state)
        cov -= np.outer(k, h @ cov)
        if j < 125:
            continue
        X, Y = x[j - 125 : j + 1], y[j - 125 : j + 1]
        slope, base = np.polyfit(X, Y, 1)
        resid = Y - slope * X - base
        phi = np.polyfit(resid[:-1], resid[1:], 1)[0]
        rows.append(
            [slope, state[1], resid[-1], phi, coint(Y, X, maxlag=1, autolag=None)[1]]
        )
    return pd.DataFrame(
        rows,
        index=closes.index[125:],
        columns=["hedge", "kalman", "residual", "phi", "pvalue"],
    )


def allocate(
    returns: pd.DataFrame,
    signals: pd.Series,
    cap: float = 0.1,
    annual: int = 365,
    method: str = "inverse",
    previous: pd.Series | None = None,
) -> pd.Series:
    from sklearn.covariance import LedoitWolf

    if not 0 < cap <= 1 or annual <= 0 or not signals.between(0, 1).all():
        raise ValueError("allocation bounds")
    r = returns.reindex(columns=signals.index).tail(126)
    if len(r) < 20 or not np.isfinite(r).all().all():
        return signals * 0.0
    cov = LedoitWolf().fit(r).covariance_ * annual
    s = signals.to_numpy(float)
    vol = np.sqrt(np.diag(cov))
    if not vol.all():
        return signals * 0.0
    if method == "equal":
        w = s
    elif method == "inverse":
        w = s / vol
    elif method == "parity":
        from scipy.optimize import minimize

        def objective(x):
            return 0.5 * x @ cov @ x - s @ np.log(x)

        result = minimize(objective, np.ones(len(s)), bounds=[(1e-8, None)] * len(s))
        if not result.success:
            return signals * 0.0
        w = result.x * (s > 0)
    elif method == "optimal":
        import cvxpy as cp

        x = cp.Variable(len(s))
        prev = (
            0 if previous is None else previous.reindex(signals.index).fillna(0).values
        )
        model = cp.Problem(
            cp.Maximize(
                (r.mean().values * annual * s) @ x
                - 3 * cp.quad_form(x, cov)
                - 0.005 * cp.norm1(x - prev)
                - 0.01 * cp.sum_squares(x)
            ),
            [x >= 0, x <= cap * s, cp.sum(x) <= 1],
        )
        model.solve()
        if model.status != "optimal":
            return signals * 0.0
        w = x.value.clip(0, cap * s)
    else:
        raise ValueError(method)
    if method != "optimal":
        w = np.minimum(w / max(w.sum(), 1e-12), cap * s)
    w = w / max(1, w.sum(), np.sqrt(w @ cov @ w) / 0.1)
    return pd.Series(w, index=signals.index)
