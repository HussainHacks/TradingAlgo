from datetime import datetime, timezone
from apex.report import period


def test_no_invented_return():
    now = datetime.now(timezone.utc)
    state = dict(capital=100000, killed=False, history=[])
    assert period(state, 1, now)["return_to_last_mark"] is None
    state["history"].append(
        dict(
            timestamp=now.isoformat(),
            equity=100100,
            fill_qty=1,
            cost=1,
            status="filled",
        )
    )
    assert period(state, 7, now)["fills"] == 1
