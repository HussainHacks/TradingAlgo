import pandas as pd
import pytest
from apex import equities, engine
from apex.data import read


def test_daily_etf(tmp_path, monkeypatch):
    for key in ["ALPACA_PAPER_KEY", "ALPACA_PAPER_SECRET"]:
        monkeypatch.setenv(key, "test")
    ix = pd.to_datetime(["2023-11-22T21:00Z", "2023-11-24T18:00Z"])
    actions = pd.DataFrame(dict(split=[1, 2], dividend=[0, 1]), index=ix)

    class Response:
        status_code = 200
        content = b"fixture"

        def json(self):
            return {
                "bars": {
                    "SPY": [
                        dict(t=f"2023-11-{d}T05:00:00Z", o=p, h=p, l=p, c=p, v=1000)
                        for d, p in [(22, 100), (24, 49)]
                    ]
                }
            }

    monkeypatch.setattr(equities.requests, "get", lambda *a, **kw: Response())
    version = equities.download_etf(
        "SPY", "2023-11-22", "2023-11-24", actions, tmp_path
    )
    raw = read(tmp_path, version)
    scaled = equities.research_prices(raw)
    assert scaled.close.tolist() == [100, 100]
    assert raw.close.tolist() == [100, 49]
    with pytest.raises(ValueError):
        engine.simulate(scaled, pd.Series(0, index=ix))
