# Research register v1 • 2026-12-13

Frozen before strategy implementation or evaluation. Any changes require another version and count as additional trials. No candidate is approved for deployment.

## Prior evidence and transfer risks

- [Moskowitz, Ooi and Pedersen](https://www.sciencedirect.com/science/article/pii/S0304405X11002613) report one to twelve months of persistence in futures, with subsequent reversal. ETF and spot crypto trend rules face whipsaws and different costs.
- [Nagel](https://www.nber.org/papers/w17653) links short-term equity reversals to liquidity provision. Adverse selection and widening spreads can consume the apparent edge.
- [Jegadeesh and Titman](https://moneytothemasses.com/wp-content/uploads/2014/08/Jegadeesh_Titman_1993.pdf) study three to twelve month winner-minus-loser stock portfolios. Long-only selection on surviving assets cannot replicate that evidence.
- [Gatev et al.](https://www.nber.org/papers/w7032) study historical US equity pairs. A selected pair can decouple permanently, and bid-ask bounce can mimic convergence.
- [Hamilton](https://doi.org/10.2307/1912559) models changes in economic dynamics. The presence of latent states does not establish profitable real-time financial signals. State labels can permute, drift and depend on initialization.

## Fixed primary hypotheses

Daily bars first. Hourly replication is a separate exploratory family. Test positive net excess over cash and volatility-matched passive exposure for each eligible rule.

1. Trend enters on EMA20 above EMA50 with price above EMA200, ADX14 at least 20 and no volatility shock. Exit on trend failure or three ATR drawdown from highest close since entry.
2. Reversion buys below minus two rolling 20-bar standard deviations in sideways markets. Exit at mean or loss of sideways classification.
3. Momentum averages 63 and 126 bar risk-normalized performance. Every 21 bars select up to three positive leaders with equal target weights and a 20 percentage point absolute turnover budget. Require a point-in-time universe.
4. Spread stationarity is diagnostic only. Estimate trailing 126-bar log hedge, test cointegration, inspect AR(1) decay and compare Kalman hedge stability. No orders.
5. Predict five-bar open-to-open return above round-trip costs from completed indicators. Logistic regression is primary. Forest and boosted trees are challengers. Test a calibrated 0.55 threshold versus constant prevalence using Brier score and net expectancy.

Compare deterministic trend and volatility states with training-only mixtures and filtered Markov states. Evaluate transition frequency, subsequent dispersion and stability across folds. Use cash under uncertainty. Compare fixed equal, inverse volatility and shrinkage covariance allocations before adoption.

## Evaluation gates

Exclude final chronological 20% upstream and seal separately before exploration if available. Where only development history is acquired, reserve future unseen observations and defer final testing. Use expanding chronological folds, minimum 252 usable training observations, then at least 63 validation observations per fold. For overlapping prediction labels purge six bars and embargo six more between training and evaluation. Fit transformations and calibration only within training. Freeze all choices before any single final evaluation.

Use subsequent tradable opens after data availability and latency. Charge commissions, spread and slippage per side, cap participation and stress doubled and quintupled costs, extra delay, nearby windows, gaps and impaired liquidity. Record all trials and compare aligned cash, passive, equal weight, simple trend and risk-matched results. Apply family-wise Bonferroni correction across all trials including failed variants. Require positive lower confidence bound for net excess via block bootstrap, at least three validation folds and 100 completed trades, positive doubled-cost expectancy, annual return above 15%, Sharpe above 1.5, Sortino above 2, drawdown below 10%, profit factor above 1.5 and positive out-of-sample expectancy. Insufficient evidence fails promotion. Assess asset, regime and period concentration before independent review.
