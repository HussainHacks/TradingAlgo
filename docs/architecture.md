# ADR 001 • Offline-first modular monolith

## Execution dependencies and owners
1. Freeze provider diligence, framework review and hypothesis register → 2. Git, Python environment and infrastructure contract → 3. data engineer validates raw UTC archives → 4. quant lead computes causal features → 5. execution engineer verifies accounting → 6–9. quant lead develops baselines, regimes, ML and allocation → 10–11. execution engineer gates and reconciles orders → 12–13. principal integrates API, React, security and telemetry → 14. independent review and tests → 15. walk-forward and stresses → 16. sealed test only for passing candidates → 17. readiness → 18. handover. Develop independent modules concurrently after registration, gate integration in dependency order. Principal reviews specialists and requests separate QA for integration.

## Framework decision
| Candidate | Maintenance and extension considerations | Correctness and licensing |
|---|---|---|
| [VectorBT](https://github.com/polakowo/vectorbt) | Fast array sweeps, Numba compatibility burden | Check clock alignment independently. [Commons Clause](https://raw.githubusercontent.com/polakowo/vectorbt/master/LICENSE.md) limits commercial reuse |
| [Backtrader](https://github.com/mementum/backtrader) | Legacy Python indicators and broker hooks, high adapter upkeep | Verify next-bar fills and stale feed handling. GPLv3 |
| [LEAN](https://github.com/QuantConnect/Lean) | Broad maintained C# engine, Python bridge adds runtime | Custom fill and fee models need calibration. Apache 2 |
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) | Rust core with Python strategies, track binary API changes | Event replay needs depth to model queues. LGPLv3 |
| [Backtesting.py](https://github.com/kernc/backtesting.py) | Compact Python extension surface, limited portfolio scope | Intrabar ambiguity persists. AGPLv3 |

No framework code imported. Maintenance assessments reflect integration burden, no release SLA assumed. Choose pandas vector screening plus separately tested event accounting to expose timing, constraints and fees. One local FastAPI process, Postgres paper ledger, immutable development files, React static build. Avoid Redis until multiple writers are justified. Never route live. Reject incomplete bars. Model next eligible open, 40+10 bp crypto or 1+4 bp ETF commission plus friction per side, no cash yield, sensitivity required. USDT par assumption adds unmodeled basis risk. Acquire only 2020–23 development history for initial daily study, reserve 2024 onward. No automatic promotion.
