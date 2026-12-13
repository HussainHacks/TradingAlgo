"""Independent vector checks on raw crypto bars. No corporate actions."""

import numpy as np
from apex.study import SYMBOLS, read, simulate, research, CAPITAL

for symbol in SYMBOLS:
    b, _ = read(symbol)
    features = research(b)
    v = b.iloc[504:]
    for rule in ("trend", "reversion"):
        target = features[rule].iloc[504:] * 0.095
        f = simulate(v, target)
        qty = f.fill_qty.cumsum()
        cash = CAPITAL - (f.fill_qty * v.open + f.cost).cumsum()
        rebuilt = cash + qty * v.close
        np.testing.assert_allclose(f.equity, rebuilt, atol=1e-7, rtol=0)
        # Decompose daily P&L into opening gap, intraday, costs.
        pnl = (
            qty.shift(fill_value=0) * (v.open - v.close.shift().fillna(v.open))
            + qty * (v.close - v.open)
            - f.cost
        )
        np.testing.assert_allclose(CAPITAL + pnl.cumsum(), f.equity, atol=1e-7, rtol=0)
        print(
            symbol,
            rule,
            "max_abs_error",
            abs(f.equity - rebuilt).max(),
            "rejections",
            sum(f.status == "rejected"),
            "asset_days_below_target",
            sum(f.exposure + 1e-5 < target.shift(1)),
        )
