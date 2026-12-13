import numpy as np
import pandas as pd
import pytest

from apex.quant import allocate, cross_section, research, signals, spread


def sample(n=500):
    rng = np.random.default_rng(23)
    idx = pd.date_range("2020", periods=n, tz="UTC")
    c = np.exp(np.cumsum(rng.normal(0.0004, 0.01, n)))
    return pd.DataFrame(
        {"open": c, "close": c, "high": c * 1.01, "low": c * 0.99, "volume": 1.0},
        index=idx,
    )


def test_features():
    x = sample()
    f = research(x)
    pd.testing.assert_frame_equal(research(x.iloc[:300]), f.iloc[:300])
    assert f.sma20.first_valid_index() == x.index[19]
    assert f.sma20.iloc[19] == pytest.approx(x.close.iloc[:20].mean())
    assert f.ema200.first_valid_index() == x.index[199]
    assert np.allclose(f.filter(regex="^p_").sum(axis=1), 1)
    assert not f.trend.iloc[:199].any()
    assert len(signals(x, "BTC")) == 2
    x.iloc[40, 0] = np.nan
    with pytest.raises(ValueError):
        research(x)


def test_universe():
    x = sample()
    c = pd.concat([x.close, x.close.shift(1).fillna(1)], axis=1)
    c.columns = ["a", "b"]
    member = c > 0
    member.iloc[-1, 0] = False
    w, _, _ = cross_section(c, member)
    assert w.iloc[-1, 0] == 0
    assert w.sum(axis=1).max() <= 0.2
    assert len(spread(c.tail(130))) == 5


@pytest.mark.parametrize("method", ["equal", "inverse", "parity", "optimal"])
def test_bounds(method):
    x = sample()
    r = x[["open", "close", "high"]].pct_change()
    w = allocate(r, pd.Series({"open": 0, "close": 0.8, "high": 1}), method=method)
    assert w["open"] == 0
    assert w.between(0, 0.1).all()
    assert 0 < w.sum() <= 1
