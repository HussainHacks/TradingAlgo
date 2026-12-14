# APEX Quant (`TradingAlgo`)

An offline-first quantitative trading research, backtesting, and paper-simulation platform built with Python (FastAPI, pandas, scikit-learn, LightGBM, XGBoost), PostgreSQL/SQLite, React/TypeScript, and Prometheus/Grafana.

> **Disclaimer:** This repository is for quantitative research and paper simulation only. No strategy is approved for live capital, and no live order routing is enabled.

---

## How the Trading Algorithm Works

The trading system is organized as a causal pipeline: **Data Validation -> Feature Engineering -> Regime Classification -> Strategy Signals -> Execution & Risk Engine**.

### 1. Causal Feature Engineering (`apex/quant.py`)
All indicators are computed strictly from completed UTC bars with `available_at` timestamp validation to prevent look-ahead bias:
- **Trend & Moving Averages:** 20, 50, and 200-bar SMAs and EMAs (`sma20/50/200`, `ema20/50/200`).
- **Momentum & Oscillators:** 14-bar Wilder-smoothed RSI, 14-bar ADX (`+DI`/`-DI`), 20-bar Rate of Change (`roc`), and a composite risk-normalized momentum score averaging 63-bar and 126-bar Sharpe-like log-return ratios.
- **Volatility & Mean Reversion:** 14-bar ATR, 20-bar log-return volatility (`vol`), realized volatility, Bollinger-style 20-bar z-score (`z = (close - sma20) / std20`), volume z-score, and cumulative drawdown.

### 2. Market Regime Classification
Before generating signals, each bar is classified into one of four regimes (`bullish`, `bearish`, `sideways`, `high_volatility`):
- **Volatility Shock Override:** If 20-bar volatility exceeds `1.5x` its 100-bar rolling median, the regime is forced to `high_volatility` and directional entries are suppressed.
- **Directional vs. Sideways Scoring:** Otherwise, trend strength is measured as `clip(ADX14 / 40, 0, 1)` with direction determined by `sign(EMA20 - EMA50)`, and `sideways` probability is `1 - strength`.

*(Exploratory Gaussian Mixture and Hidden Markov Model regime estimators are also available in `apex/quant.py`, and ML return classifiers—Logistic Regression, Random Forest, LightGBM, and XGBoost—are evaluated in `apex/learning.py` using purged, embargoed expanding folds.)*

### 3. Core Trading Strategies
- **Trend Following (`trend`):**
  - **Entry:** Regime is `bullish` (`EMA20 > EMA50`, no volatility shock), `close > EMA200`, and `ADX(14) >= 20`.
  - **Exit:** Exits immediately if the regime leaves `bullish`, `close <= EMA200`, `ADX(14) < 20`, or if `close` drops by `3 * ATR(14)` below the highest close reached since entry.
- **Mean Reversion (`reversion`):**
  - **Entry:** Regime is `sideways` and price falls more than 2 standard deviations below its 20-bar mean (`z < -2`).
  - **Exit:** Holds until price reverts back to the 20-bar mean (`z >= 0`) or the `sideways` regime ends.
- **Cross-Sectional Momentum (Research):** Ranks eligible assets every 21 bars by the 63/126-bar risk-normalized momentum score, selecting up to 3 positive leaders with equal target weights under a 20% turnover budget.

### 4. Execution Simulator & Risk Controls (`apex/engine.py`)
- **Next-Bar Open Fills:** Signals generated at bar close wait `delay` bars (default `1`) and execute as single-bar Immediate-or-Cancel (IOC) orders at the next eligible open.
- **Transaction Cost & Liquidity Model:** Charges per-side commission (`40 bp` crypto / `1 bp` ETF) plus half-spread and adverse impact (`10 bp` crypto / `4 bp` ETF, widened by opening quotes if supplied), capped at `0.1%` of the prior bar's volume.
- **Position Sizing & Circuit Breakers:**
  - Risk-budgeted sizing (`0.5%` equity risk against `max(5%, 2 * period_vol)`), capped at `10%` per asset (`9.5%` in development studies).
  - **Loss Limits:** Halts new additions on `2%` daily or `4%` weekly loss, halves allowed additions at `5%` peak drawdown, and latches a persistent kill switch at `10%` drawdown.

### 5. Stress Testing & Validation (`apex/study.py`, `apex/analytics.py`)
Strategies are warmed up for 504 bars and evaluated across 8 scenarios (`base`, `double` cost, `five`x cost, `delay` +1 bar, `thin` liquidity, `gap` -35% repricing, `shock` alternating -15% weeks, and `size` 8% target) against passive buy-and-hold, volatility-matched passive, and a simple `EMA20 > EMA50` baseline using 21-day circular block bootstrap confidence intervals.

---

## Project Structure

```text
├── apex/               # Core Python package (quant, engine, study, learning, api, data, report)
├── infra/              # PostgreSQL schema (001.sql), Prometheus & alert configs
├── tests/              # Pytest unit, integration, and review suites
├── web/                # React + TypeScript trading desk UI & Playwright tests
├── bootstrap.py        # Initial environment & ledger setup
├── compose.yaml        # Docker Compose stack (desk, postgres, prometheus, grafana)
├── Dockerfile          # Container build for the desk service
├── inventory.py        # Dependency & SBOM inventory generator
└── reconcile.py        # Ledger and study reconciliation script
```

---

## Quick Start

### Docker (Desk + Postgres + Monitoring)
```powershell
docker compose --profile monitor up --build -d --wait
docker compose --profile monitor ps
```
- **Web Desk:** `http://127.0.0.1:8042` (use `APEX_VIEW` or `APEX_ADMIN` from `.env`)
- **Grafana:** `http://127.0.0.1:3042`

### Local Development
```powershell
uv venv --python 3.12
uv pip sync requirements.txt
.venv/Scripts/python bootstrap.py
```

Run a development study on local data (`.local/BTCUSDT.parquet`, `.local/ETHUSDT.parquet`):
```powershell
foreach ($symbol in 'BTCUSDT','ETHUSDT') {
  .venv/Scripts/python -m apex.data $symbol
  .venv/Scripts/python -m apex.study $symbol trend
  .venv/Scripts/python -m apex.study $symbol reversion
}
.venv/Scripts/python reconcile.py
.venv/Scripts/python -m apex.learning .local/BTCUSDT.parquet
```

---

## Tests

```powershell
.venv/Scripts/python -m pytest -q --capture=sys --cov=apex
.venv/Scripts/python inventory.py

cd web
npm.cmd ci --ignore-scripts
npm.cmd run build
npm.cmd test
```

---

## License

MIT. See [LICENSE](LICENSE).
