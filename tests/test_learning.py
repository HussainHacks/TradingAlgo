import numpy as np
import pandas as pd
import pytest

from apex.learning import evaluate, regimes


@pytest.mark.parametrize("kind", ["mixture", "hmm"])
def test_filters(kind):
    x = pd.DataFrame(np.random.default_rng(123).normal(size=(360, 3)))
    a = regimes(x[:300], x[300:], kind)
    b = regimes(x[:300], x[300:330], kind)
    pd.testing.assert_frame_equal(a.iloc[:30], b)
    assert np.allclose(a.iloc[:, :4].sum(axis=1), 1)


def test_calibration():
    close = np.exp(np.random.default_rng(73).normal(size=600).cumsum() * 0.02)
    bars = pd.DataFrame(
        {
            "open": close,
            "close": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "volume": 1.0,
        },
        index=pd.date_range("2020", periods=len(close), tz="UTC"),
    )
    metrics = evaluate(bars)
    assert len(metrics) == 8
    assert metrics.brier.between(0, 1).all()
    assert (metrics.end < metrics.cal_start).all()
    assert (metrics.cal_end < metrics.validation).all()
    assert not metrics.approved.any()
