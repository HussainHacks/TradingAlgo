# Development and stress report

Latest completed run per asset and rule. These are simulated results. Each isolated account starts at $100,000 with a 9.5% target on eligible bars. USDT is valued at par. The first 504 observations warm up the policy. The subsequent windows form one continuous portfolio with no parameter refitting. Cash earns zero. Positions remain marked at the last close. Trades count only flat-to-flat episodes.

A positive total can coexist with negative closed-trade expectancy. Exposure is capped while passive holds one full unit of capital. Matched passive scales realized benchmark returns to sample volatility after the fact, with no rebalancing costs. This is descriptive only. The fast screen omits drift trades and ignores risk rejections. Event results determine evaluation.

Intervals are mean daily excess in basis points from 20,000 circular 21-day block samples. Bonferroni uses a conservative 128-comparison budget for this fixed study. Extreme tails depend on about four samples each. Do not infer significance. Repeated exploratory trials beyond that budget require a new correction.

Stress entries show total returns. Double and five multiply both fee and impact. Delay adds one bar. Thin retains one millionth of observed volume. Gap permanently cuts prices 35% halfway through evaluation. Shock applies a 15% alternating weekly discount. Size uses an 8% target. These perturbations are hypothetical.

## BTCUSDT · reversion

Run `11eb19835187450dadb05919f25b395a` · dataset SHA-256 `998987e9c2c9bb7f9419ef1ac7a778e88c726ade1ca1a91927972280538c1dfd`

Passive -1.81%, matched 0.52%, simple trend 2.54%. Screen minus event 0.01%.
Cash excess interval (-0.581, 0.277). Matched excess interval (-0.707, 0.408).

|Scenario|Net|CAGR|Sharpe|Max DD|Trades|Cost USD|Expectancy USD|
|---|---:|---:|---:|---:|---:|---:|---:|
|base|-0.57%|-0.22%|-0.314|1.03%|3|297.61|-189.164|
|double|-0.86%|-0.33%|-0.472|1.23%|3|592.50|-286.978|
|five|-1.73%|-0.66%|-0.870|1.94%|3|1465.91|-576.702|
|delay|-0.85%|-0.33%|-0.713|1.14%|3|285.48|-284.437|
|thin|-0.00%|-0.00%|-0.494|0.00%|3|0.25|-0.292|
|gap|-0.57%|-0.22%|-0.314|1.03%|3|297.61|-189.164|
|shock|2.27%|0.86%|0.756|0.54%|5|308.04|453.342|
|size|-0.48%|-0.18%|-0.314|0.86%|3|250.78|-159.157|

|Start UTC|End UTC|Prior bars|Policy|Passive|
|---|---|---:|---:|---:|
|2021-05-20|2021-10-03|504|0.00%|10.61%|
|2021-10-04|2022-02-17|641|0.00%|-7.90%|
|2022-02-18|2022-07-04|778|-0.04%|-55.97%|
|2022-07-05|2022-11-18|915|0.00%|-13.58%|
|2022-11-19|2023-04-04|1052|0.00%|66.54%|
|2023-04-05|2023-08-18|1189|-0.29%|-4.23%|
|2023-08-19|2024-01-01|1325|-0.24%|58.82%|

Promotion blocked. Completed 3 of 100 required trades. No final test.

## BTCUSDT · trend

Run `a2c34a77d2ab43378153e1298c765c62` · dataset SHA-256 `998987e9c2c9bb7f9419ef1ac7a778e88c726ade1ca1a91927972280538c1dfd`

Passive -1.81%, matched 2.12%, simple trend 2.54%. Screen minus event 0.46%.
Cash excess interval (-1.242, 1.745). Matched excess interval (-1.55, 1.512).

|Scenario|Net|CAGR|Sharpe|Max DD|Trades|Cost USD|Expectancy USD|
|---|---:|---:|---:|---:|---:|---:|---:|
|base|1.59%|0.60%|0.224|4.34%|20|2136.17|-12.250|
|double|-0.55%|-0.21%|-0.059|5.78%|20|4205.56|-112.800|
|five|-8.46%|-3.31%|-1.285|10.11%|20|8790.89|-422.869|
|delay|-0.40%|-0.15%|-0.039|6.65%|18|1730.84|-114.079|
|thin|-0.04%|-0.01%|-0.250|0.15%|1|7.15|-60.671|
|gap|1.21%|0.46%|0.188|4.70%|14|1540.15|-44.230|
|shock|-10.34%|-4.08%|-1.691|10.34%|16|1034.86|-645.970|
|size|1.44%|0.55%|0.237|3.62%|20|1811.83|-5.467|

|Start UTC|End UTC|Prior bars|Policy|Passive|
|---|---|---:|---:|---:|
|2021-05-20|2021-10-03|504|-0.48%|10.61%|
|2021-10-04|2022-02-17|641|0.76%|-7.90%|
|2022-02-18|2022-07-04|778|-0.91%|-55.97%|
|2022-07-05|2022-11-18|915|0.00%|-13.58%|
|2022-11-19|2023-04-04|1052|-0.09%|66.54%|
|2023-04-05|2023-08-18|1189|-0.41%|-4.23%|
|2023-08-19|2024-01-01|1325|2.76%|58.82%|

Promotion blocked. Completed 20 of 100 required trades. No final test.

## ETHUSDT · reversion

Run `d62bb490ded5400c83e45c2904959069` · dataset SHA-256 `425e156a450a6798f423ce5e7dee90b59410f37d7dbe88e1e74ae3c801abedcf`

Passive -32.73%, matched 0.34%, simple trend 2.49%. Screen minus event 0.13%.
Cash excess interval (-0.179, 0.842). Matched excess interval (-0.409, 0.868).

|Scenario|Net|CAGR|Sharpe|Max DD|Trades|Cost USD|Expectancy USD|
|---|---:|---:|---:|---:|---:|---:|---:|
|base|0.96%|0.37%|0.570|0.55%|3|290.73|320.127|
|double|0.67%|0.25%|0.392|0.66%|3|580.26|222.979|
|five|-0.20%|-0.08%|-0.100|0.98%|3|1441.43|-65.978|
|delay|0.89%|0.34%|0.531|0.57%|3|250.30|297.417|
|thin|0.00%|0.00%|0.591|0.00%|3|0.10|0.168|
|gap|1.25%|0.47%|0.805|0.19%|2|199.04|624.184|
|shock|1.72%|0.65%|0.407|1.18%|5|369.18|343.760|
|size|0.84%|0.32%|0.588|0.46%|3|244.70|278.778|

|Start UTC|End UTC|Prior bars|Policy|Passive|
|---|---|---:|---:|---:|
|2021-05-20|2021-10-03|504|0.00%|-0.12%|
|2021-10-04|2022-02-17|641|0.00%|-7.84%|
|2022-02-18|2022-07-04|778|0.00%|-65.59%|
|2022-07-05|2022-11-18|915|-0.28%|11.74%|
|2022-11-19|2023-04-04|1052|1.39%|50.82%|
|2023-04-05|2023-08-18|1189|-0.14%|-7.13%|
|2023-08-19|2024-01-01|1325|0.00%|35.71%|

Promotion blocked. Completed 3 of 100 required trades. No final test.

## ETHUSDT · trend

Run `5e3c396365ce4ffa938a18a630403a4e` · dataset SHA-256 `425e156a450a6798f423ce5e7dee90b59410f37d7dbe88e1e74ae3c801abedcf`

Passive -32.73%, matched 1.68%, simple trend 2.49%. Screen minus event 1.26%.
Cash excess interval (-1.026, 2.313). Matched excess interval (-1.586, 2.178).

|Scenario|Net|CAGR|Sharpe|Max DD|Trades|Cost USD|Expectancy USD|
|---|---:|---:|---:|---:|---:|---:|---:|
|base|4.96%|1.86%|0.567|2.96%|14|1643.24|269.672|
|double|3.28%|1.24%|0.384|3.59%|14|3254.20|156.527|
|five|-1.34%|-0.51%|-0.137|7.14%|14|7349.68|-147.149|
|delay|3.05%|1.15%|0.353|4.50%|13|1436.45|153.690|
|thin|-0.03%|-0.01%|-0.233|0.10%|3|3.20|-9.587|
|gap|4.54%|1.71%|0.549|2.96%|12|1418.69|280.071|
|shock|-8.70%|-3.41%|-1.148|10.87%|22|1243.52|-395.553|
|size|4.46%|1.68%|0.601|2.37%|14|1405.60|248.039|

|Start UTC|End UTC|Prior bars|Policy|Passive|
|---|---|---:|---:|---:|
|2021-05-20|2021-10-03|504|1.51%|-0.12%|
|2021-10-04|2022-02-17|641|1.60%|-7.84%|
|2022-02-18|2022-07-04|778|-0.99%|-65.59%|
|2022-07-05|2022-11-18|915|0.00%|11.74%|
|2022-11-19|2023-04-04|1052|0.19%|50.82%|
|2023-04-05|2023-08-18|1189|-0.17%|-7.13%|
|2023-08-19|2024-01-01|1325|2.76%|35.71%|

Promotion blocked. Completed 14 of 100 required trades. No final test.
