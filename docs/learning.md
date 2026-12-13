# Development classifier comparison

Run `python -m apex.learning .local/BTCUSDT.parquet` against the 2020–2023 daily development file only. This offline CLI trusts the supplied development boundary. Do not pass a file containing reserved observations. The evaluation used 15 expanding folds per model, 63 observations per validation fold, a 63-bar sigmoid calibration segment and two 12-bar separation gaps. Each training set fits its own scaler. The label tests whether the following open to the sixth open exceeds 1% simple return, a 50 bp per-side cost approximation. Continuous crypto markets offer no feed latency allowance at the following open. Overlapping labels, approximate costs and threshold counts do not represent executable trades.

| Forecast | Mean validation Brier score |
|---|---:|
| Constant training prevalence | 0.251622 |
| Logistic | 0.265288 |
| Random forest | 0.262505 |
| LightGBM | 0.258169 |
| XGBoost | 0.264918 |

Lower is better. All four candidates failed to improve on constant prevalence. None qualifies for promotion. No holdout or paper return is reported.

The latest fold summary is in `.local/ml.csv`. The local file registry under `.local/registry` stores an unapproved model, scaler, calibration fit, importance vector, periods, drift summaries and environment metadata per successful fold. Repeating the same key refreshes that entry. Git HEAD describes the base commit during development and can omit uncommitted changes. Use a clean checkout for archival runs. Never deserialize untrusted joblib files. There is no automatic promotion, runtime model loader, MLflow server, operational drift alert or deployed champion.

The deterministic regime scores interpolate ADX strength against sideways weight, with a high volatility override. They are heuristic and uncalibrated. The separate HMM and mixture tools expose latent state probabilities without economic labels. Prefix invariance tests check inference timing. Out-of-sample regime stability, change-point validity and economic benefit remain unestablished. Portfolio allocation bounds individual assets and forecast volatility before the independent risk gate. The cross-sectional selector requires synchronous membership data. Forced removals can exceed the ordinary turnover budget. Pair diagnostics do not authorize shorting.
