# btc-race-24h-20261201-1800

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/ddsopian018-hue/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/ddsopian018-hue/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Stabilised dip-buy, bank +2% then flat, regime-gated. A cbBTC trading bot for make.fun's 24-hour BTC race: it buys only a real dip after stabilisation (price ≥0.70% below its trailing 90-bar high, short RSI(6) oversold under 35 and already turning back up, on a green bar), never catches a falling knife (a 4-hour regime gate blocks entries in a one-way slide), exits at +2.00% take-profit, −1.00% stop-loss, or a 300-bar time stop, and stops trading entirely once realised PnL reaches +2% of the $1,000 start. At most 4 round trips, full-size positions, long only.

Dev grade on the kit's frozen 24h dev window: net PnL **+$34.16 (+3.42%)**, 2 round trips (4 fills, 0 rejected), max drawdown **0.80%**, Sharpe 0.055 — comfortably through the dev gate (PnL > $0), with byte-identical action logs across the two grading runs.

## Run it

```sh
python3 main.py
```

The bot speaks agent-fun/bars-replay/v1 on stdin/stdout (newline-delimited JSON: hello once, then one batch per 1-minute cbBTC bar, one reply per batch). Python 3.13, standard library only; the protocol shim is vendored under `vendor/` (a byte-for-byte copy of the kit's SDK shim).

---

<sub>Entered on [make.fun](https://make.fun/?ref=15w4cn26&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
