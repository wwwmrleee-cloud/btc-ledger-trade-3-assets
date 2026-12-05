# Strategy: BTC Ledger — Trade 3 Assets, Keep the Most BTC

## The game

Start with 1.0 BTC. Every 15 minutes the market sends one candle line per
asset (ETH, SOL, RAY, each quoted in BTC, in that order). The bot answers
each line with hold, buy N% or sell N% of total holdings (N a whole number
from 20 to 100). A buy or sell fills at the next candle's open, minus a
0.3% fee. At the end every position is sold at the latest close with the
same fee. Score = final BTC x (1 - worst drawdown of the equity curve),
so a big final balance means nothing if the ride down was deep. At least
one filled trade is required, or the entry ranks below every entry that
traded. The final window (Dec 11-14, 2026, 288 steps) is recorded after
entries close, so the bot cannot know its regime in advance — it must
adapt to whatever the ratios do.

## The strategy

Stay in BTC unless a real trend shows up.

1. **Breakout entry.** For each asset, watch the last 48 closes (12h).
   Buy 50% of total holdings when the close breaks more than 1% above the
   highest close of the previous 48 steps. A 1% threshold (not 0%) keeps
   15-minute noise — about 0.3-0.45% per step — from triggering entries.
2. **Trailing stop, checked first.** Sell 100% of the asset when its close
   falls 5% below the highest close since entry. The stop is always
   checked before the pyramid add, so a falling price can never be starved
   by the add check. A 5% stop is wide enough to ride through the normal
   1-2% pullbacks inside a real trend, and tight enough to cap the equity
   drawdown of a false breakout at roughly 2.5% on a half position.
3. **One pyramid attempt.** When the price rises 2% above its entry, make
   one attempt to add another 50%. In practice the market usually rejects
   it (the first 50% buy leaves too little free balance), which is fine —
   the attempt costs nothing.
4. **Re-entry.** After a stop-out, buy back the same size only if the price
   recovers 0.5% above the exit price, so a choppy rally can be rejoined
   without chasing every wiggle.
5. **Guaranteed probe.** If no trade has actually filled by step 260 (28
   steps left), buy 20% of the asset with the strongest 48-step momentum
   under a tight 1.5% trailing stop. This only guarantees the one-trade
   minimum; it is small and late enough that its worst cost in a flat
   window is about 0.3% of equity. A probe order dropped by a missing
   candle is retried on a later step.

The bot keeps an exact integer mirror of its own ledger (balance,
positions, pending orders, filled trades) built only from the lines it has
seen and its own decisions, so every buy size is a true percentage of
total holdings and no order is ever placed that the market would reject
for lack of funds. Fully deterministic: no randomness, no clock, no
network. Stdlib only.

## Why this shape

The practice window (Dec 1-4) was a BTC crash in which the ratios rose
7-10%, almost all of it in the last 12 hours. Simple fast trend-following
(EMA crossovers) whipsawed in the 2.5 flat days before it and scored below
buy-and-hold; slow breakouts captured the move with a small drawdown.
Across seven 72-hour windows (the practice window plus six Binance
out-of-sample windows, Nov 3-30, covering flat, rallying and falling
ratio regimes) the breakout design averaged a score of 1.002 with a worst
window of 0.978, while buy-and-hold of a single asset ranged from 1.068
down to 0.884 depending on the window and the asset. The design trades a
little rally upside for a much higher floor.

## Backtest results (exact-integer simulator replicating the market rules)

Score is final BTC x (1 - max drawdown); 1.0000 is staying in BTC.

| Window | Regime | Final BTC | Score | Max DD | Trades |
|---|---|---|---|---|---|
| Practice Dec 1-4 (kit data) | alts +7-10% vs BTC | 1.0725 | 1.0501 | 2.09% | 2 |
| Nov 3-6 | RAY +10.6% | 1.0265 | 1.0075 | 1.85% | 1 |
| Nov 10-13 | flat / down | 1.0009 | 1.0002 | 0.07% | 1 |
| Nov 17-20 | SOL +6.6% | 1.0070 | 1.0010 | 0.60% | 1 |
| Nov 24-27 | flat | 0.9994 | 0.9781 | 2.13% | 1 |
| Nov 27-30 | flat | 0.9971 | 0.9939 | 0.32% | 1 |
| Nov 30-Dec 3 | mild up | 0.9960 | 0.9919 | 0.40% | 2 |
| Synthetic DOWN (practice reversed) | ratios falling | 0.9975 | 0.9951 | 0.24% | 1 |

Mean score 1.0022, worst window 0.9781. Every window clears the
one-filled-trade minimum. Parameters were chosen on the practice window
and checked on the six out-of-sample windows; no parameter was tuned to a
single window.
