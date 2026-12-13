import pandas as pd
import pytest
from apex.analytics import bootstrap, metrics, screening


def test_clock():
    b = pd.DataFrame(dict(open=[1, 10, 11], close=[2, 4, 11]))
    assert screening(b, pd.Series([1, 0, 0]), 0).tolist() == pytest.approx([0, 0.1, 0])
    with pytest.raises(ValueError):
        screening(b, pd.Series([1, 1, 1]), delay=0)


def test_flat_to_flat():
    f = pd.DataFrame(
        dict(
            equity=[90, 110, 95, 90],
            cash=[0, 110, 0, 90],
            qty=[1, 0, 1, 0],
            turnover=[100] * 4,
            exposure=[1, 0, 1, 0],
            cost=[1] * 4,
        )
    )
    m = metrics(f, f.equity, 100, 4)
    assert m["expectancy"] == -5 and m["profit_factor"] == 0.5
    assert m["underwater_bars"] == 2 and m["beta"] == pytest.approx(1)
    assert m["drawdown"] == pytest.approx(20 / 110)
    assert bootstrap([0] * 80, 2) == [0, 0]
