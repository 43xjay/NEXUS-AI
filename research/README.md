# Reproducing the Kraken experiments

Use a separate development environment with Python 3.12. Run these commands in the source root. Public quarterly archives can change. Compare the downloaded manifest with the committed one before training. The trainer rewrites numerical research artifacts. Preserve prior versions under source control.

```sh
python -m pip install -r research/requirements.txt
python -m research.fetch
diff research/sources.json .runtime/kraken/sources.json
OPENBLAS_NUM_THREADS=1 python -m research.train
```

No trading keys are needed. Inputs are six USD pairs in Kraken OHLCVT Q1–Q3 2026. The downloader reads the chosen archive members over byte ranges, checks ZIP integrity and records digests. The raw files stay outside the release. The three models overlap in coverage, so their rows and examples must not be summed as independent data.

For each instrument, the training program runs the default rule scanner on the previous 120 available closed one-minute candles. It only retains qualifying buy proposals. It uses observed rolling volume, estimated best size equal to 5% of the preceding minute’s volume, a 0.08% spread and a symmetric book. There is no historical trade-count input for the separate meme momentum strategy. D1 measures ordinary spot proposals on DOGE. Its 216 training examples offer little evidence.

Each target is the net percentage return following the next open through default target, stop, trailing exit or three-hour expiry. The label uses 0.4% fees and 0.025% slippage per side. Drop labels crossing a period boundary or missing a minute within the horizon. Closely spaced labels overlap and are not independent. Replays use the decimal broker with quantity-dependent slippage, estimated depth and partial fills. Open positions at a boundary remain marked. Continuous histories are required for entries. Skipped bars and missing order books can distort exits. The baseline and filtered accounts both start fresh with $10,000 per asset per period.

K1 fits BTC, ETH and SOL from January through April. May and June are validation. K2 adds XRP and ADA, trains through May and reserves June for validation. D1 fits only DOGE on the second schedule. A conservative exclusion at the May boundary is retained from the original preprocessing. All use the July–September test window. The second pass followed review of the first pass, so future validation should freeze these artifacts and use a genuinely new period.

The fixed gradient boosting regressor uses 60 depth-two trees, 50 examples per leaf minimum, learning rate 0.05 and seed 7. Only predicted net returns above zero pass the simulated filter. Inputs include momentum, relative volume, RSI, EMA spread, normalized MACD histogram, normalized ATR, 20-close z-score and distance to VWAP, support and resistance. The trainer compares predictions against the portable numeric tree export. There is no probability calibration. A decision to skip every trade yields no evidence of profitability.

Model lab monitors current paper proposals without changing orders. Backtesting can replay the same filter on recent Kraken history for supported pairs. These short-window results can differ from the historical study because of the selected rules, history length, available volume and capital.
