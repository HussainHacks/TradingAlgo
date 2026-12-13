import io
import zipfile

import pandas as pd
import pytest

from apex.data import (
    FIELDS,
    Archive,
    Asset,
    Kraken,
    digest,
    grid,
    read,
    save,
    total_return_index,
    validate,
)

ASSET = Asset("BTCUSDT")


@pytest.fixture
def frame():
    index = pd.date_range("2022-01-01", periods=3, tz="UTC", name="timestamp")
    return pd.DataFrame([[10, 11, 9, 10, 100]] * 3, index=index, columns=FIELDS)


def test_quality(frame):
    validate(frame, ASSET, "1d")
    for bad in (
        frame.iloc[[0, 2]],
        frame.iloc[[0, 0]],
        frame.iloc[::-1],
        frame.assign(close=12),
        frame.assign(volume=-1),
        frame.assign(high=float("inf")),
        frame.assign(bid=10, ask=9),
        frame.assign(split=0),
        frame.assign(close=[10, 10, 100], high=101),
    ):
        with pytest.raises(ValueError):
            validate(bad, ASSET, "1d")
    with pytest.raises(ValueError, match="stale"):
        validate(frame, ASSET, "1d", now="2023-02-01T00:00Z", max_age="24h")


def test_actions(frame):
    raw = frame.assign(close=[100, 49, 50], split=[1, 2, 1], dividend=[0, 1, 0])
    assert list(total_return_index(raw)) == pytest.approx([1, 1, 50 / 49])
    assert raw.close.iloc[1] == 49


def test_session():
    stock = Asset("SPY", "USD", "XNYS", delisted="2022-11-28T00:00Z")
    hours = grid(stock, "1h", "2022-11-24T00:00Z", "2022-11-28T22:00Z")
    assert len(hours) == 4
    assert hours[-1] == pd.Timestamp("2022-11-25T18:00Z")


def test_versions(frame, tmp_path):
    version = save(tmp_path, frame, ASSET, "1d", [])
    pd.testing.assert_frame_equal(frame, read(tmp_path, version), check_freq=False)
    (tmp_path / "versions" / (version + ".parquet")).write_bytes(b"bad")
    with pytest.raises(ValueError, match="checksum"):
        read(tmp_path, version)


@pytest.mark.parametrize("year,scale", [(2022, 1000000), (2025, 1000)])
def test_archive(tmp_path, year, scale):
    buf = io.BytesIO()
    name = f"BTCUSDT-1d-{year}-01"
    start = pd.Timestamp(f"{year}-01-01", tz="UTC")
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name + ".csv", f"{start.value // scale},10,11,9,10,20\n")
    payload = buf.getvalue()
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "log.txt").write_text(f"{name}.zip {digest(payload)}\n")
    (raw / (digest(payload) + ".zip")).write_bytes(payload)
    end = start + pd.Timedelta(days=1)
    bars = Archive(tmp_path).bars(ASSET, "1d", end, end)
    assert bars.index[0] == end
    assert bars.attrs["sources"] == [digest(payload)]


def test_kraken():
    with pytest.raises(ValueError):
        Kraken.pair(ASSET)
    assert Kraken.pair(Asset("BTCUSD", "USD")) == "BTC/USD"
    f = Kraken.normalize([[0, 1, 1, 1, 1, 1]], "1h")
    assert f.index[0] == pd.Timestamp("1970-01-01T01:00Z")
