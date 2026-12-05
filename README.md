# btc-ledger-trade-3-assets

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wwwmrleee-cloud/btc-ledger-trade-3-assets/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/wwwmrleee-cloud/btc-ledger-trade-3-assets/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A risk-managed trend bot for make.fun's "BTC Ledger: Trade 3 Assets, Keep the Most BTC" bounty. It starts with 1.0 BTC of paper funds and trades ETH, SOL and RAY (each quoted in BTC) on 15-minute candles. It stays in BTC unless a real trend shows up: it buys 50% of total holdings when a close breaks more than 1% above the highest close of the previous 48 steps (12 hours), sells everything on a 5% trailing stop, and buys back on a 0.5% recovery after a stop-out. If no trade has filled by step 260 it takes a small 20% probe in the strongest-momentum asset so the entry always clears the one-filled-trade minimum. See STRATEGY.md for the full design and backtest results.

## Run it

```sh
python3 main.py < candles.ndjson
```

The bot reads one JSON candle line per stdin line (`{"asset": "ETH", "t": 1796084100000, "open": "...", "high": "...", "low": "...", "close": "...", "volume": "0"}` with prices as integer strings in pBTC per whole unit) and prints exactly one JSON answer per line (`{"action": "hold"}` or `{"action": "buy", "pct": 50}` / `{"action": "sell", "pct": 100}`), then exits on EOF. Python 3 stdlib only, fully deterministic, no network.

---

<sub>Entered on [make.fun](https://make.fun/?ref=x0yy8q40&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
