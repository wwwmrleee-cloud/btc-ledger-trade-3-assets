#!/usr/bin/env python3
"""BTC Ledger trading bot.

Strategy (plain words): stay in BTC unless a real trend shows up.
For each of ETH, SOL and RAY (quoted in BTC) the bot watches the last 48
closes (12 hours). It buys 50% of total holdings when the close breaks more
than 1% above the highest close of the previous 48 steps, and sells
everything on a 5% trailing stop below the peak since entry (the stop is
always checked before any add, so a falling price can never be starved by
the pyramid check). When the price rises 2% above its entry it makes one
attempt to add another 50% (usually the market rejects it for lack of free
balance, which is fine). After a stop-out it buys back only if the price
recovers 0.5% above the exit price. If no trade has actually FILLED by
step 260 (28 steps left) it buys 20% of the asset with the strongest
48-step momentum under a tight 1.5% trailing stop, so the entry always
clears the one-filled-trade minimum; a probe order dropped by a missing
candle is retried on a later step. The bot tracks its own ledger (balance,
positions, pending orders, filled trades) exactly as the market rules
define it, so every buy size is a true percentage of total holdings and
no order is ever placed that the market would reject for lack of funds.

I/O: read one JSON candle line per stdin line, print exactly one JSON
answer per line ({"action": "hold"} or {"action": "buy"/"sell",
"pct": N}), flush after each, exit promptly on EOF. Stdlib only, fully
deterministic, no network, no time, no randomness.
"""

import json
import sys

ASSETS = ("ETH", "SOL", "RAY")
SCALE = 10 ** 12
START_PBTC = 10 ** 12
FEE_NUM = 9970
FEE_DEN = 10000

N_HIGH = 48            # lookback for the breakout high, in steps (12h)
BREAKOUT_THR = 0.01    # close must beat the 48-step high by this much
STOP = 0.05            # trailing stop below the peak since entry
ADD_THR = 0.02         # pyramid: one add attempt when up this much
REENTER_THR = 0.005    # re-enter when recovered this much above exit price
BUY_PCT = 50           # first buy, percent of total holdings
ADD_PCT = 50           # pyramid add, percent of total holdings
PROBE_STEP = 260       # step at which the guaranteed probe may fire
PROBE_PCT = 20         # probe size, percent of total holdings
PROBE_STOP = 0.015     # probe trailing stop
PROBE_LOOKBACK = 48    # momentum lookback for picking the probe asset


def value_pbtc(qty, price):
    """value(q, p) = floor(q * p / 10^12)."""
    return (qty * price) // SCALE


class Ledger:
    """Exact-integer mirror of the market ledger, from the rules text."""

    def __init__(self):
        self.balance = START_PBTC
        self.pos = {a: 0 for a in ASSETS}
        self.latest = {}
        self.pending = []
        self.pending_buy_spend = 0
        self.filled_trades = 0
        self.seen_t = set()
        self.step_ms = None

    def total_holdings(self):
        total = self.balance
        for a, q in self.pos.items():
            if q and a in self.latest:
                total += value_pbtc(q, self.latest[a])
        return total

    def note_time(self, t):
        if t in self.seen_t:
            return
        if self.seen_t:
            gaps = [abs(t - u) for u in self.seen_t]
            step = min(gaps)
            if self.step_ms is None or step < self.step_ms:
                self.step_ms = step
        self.seen_t.add(t)

    def apply_fills(self, asset, t, open_price):
        """Apply (or drop) this asset's pending orders at this line's open.
        Returns a list of dropped orders as (asset, kind) pairs."""
        dropped = []
        kept = []
        for order in self.pending:
            if order["asset"] != asset:
                kept.append(order)
                continue
            if self.step_ms is not None and t - order["t"] > self.step_ms:
                dropped.append((asset, order["kind"]))
                if order["kind"] == "buy":
                    self.pending_buy_spend -= order["spend"]
                continue
            if self.step_ms is not None and t - order["t"] < self.step_ms:
                kept.append(order)
                continue
            if order["kind"] == "buy":
                spend = order["spend"]
                after_fee = (spend * FEE_NUM) // FEE_DEN
                qty = (after_fee * SCALE) // open_price
                self.pending_buy_spend -= spend
                if qty == 0:
                    dropped.append((asset, "buy"))
                    continue
                self.balance -= spend
                self.pos[asset] += qty
                self.filled_trades += 1
            else:
                qty = min(order["qty"], self.pos[asset])
                if qty == 0:
                    dropped.append((asset, "sell"))
                    continue
                proceeds = (value_pbtc(qty, open_price) * FEE_NUM) // FEE_DEN
                self.pos[asset] -= qty
                self.balance += proceeds
                self.filled_trades += 1
        self.pending = kept
        return dropped

    def try_buy(self, asset, pct, t):
        spend = (self.total_holdings() * pct) // 100
        if spend > self.balance - self.pending_buy_spend:
            return False
        self.pending.append({"asset": asset, "kind": "buy",
                             "spend": spend, "t": t})
        self.pending_buy_spend += spend
        return True

    def try_sell(self, asset, pct, t):
        if self.pos[asset] == 0 or asset not in self.latest:
            return False
        amount = ((self.total_holdings() * pct) // 100) * SCALE \
            // self.latest[asset]
        if amount <= 0:
            return False
        qty = min(amount, self.pos[asset])
        self.pending.append({"asset": asset, "kind": "sell",
                             "qty": qty, "t": t})
        return True

    def has_pending(self, asset, kind):
        return any(o["asset"] == asset and o["kind"] == kind
                   for o in self.pending)


class Strategy:
    """Breakout + trailing stop, with a guaranteed late probe."""

    def __init__(self, ledger):
        self.ledger = ledger
        self.closes = {a: [] for a in ASSETS}
        self.state = {a: {"in": False, "peak": 0, "entry": 0,
                          "added": False, "exit_price": 0,
                          "stop": STOP, "size": BUY_PCT,
                          "was_probe": False} for a in ASSETS}
        self.probe_done = False

    def step_index(self):
        return len(self.ledger.seen_t) - 1

    def reconcile(self, asset):
        """Heal any drift between strategy state and the real ledger."""
        st = self.state[asset]
        if st["in"] and self.ledger.pos[asset] == 0 \
                and not self.ledger.has_pending(asset, "buy"):
            st["in"] = False
            st["added"] = False
            st["exit_price"] = 0
        if not st["in"] and self.ledger.pos[asset] > 0 \
                and not self.ledger.has_pending(asset, "sell"):
            st["in"] = True
            st["peak"] = self.closes[asset][-1]
            st["entry"] = self.closes[asset][-1]
            st["added"] = True
            st["stop"] = STOP
            st["was_probe"] = False

    def reset_after_dropped_buy(self, asset):
        st = self.state[asset]
        was_probe = st["was_probe"]
        st["in"] = False
        st["added"] = False
        st["exit_price"] = 0
        st["was_probe"] = False
        if was_probe:
            self.probe_done = False

    def restore_after_dropped_sell(self, asset):
        st = self.state[asset]
        st["in"] = True
        st["peak"] = self.closes[asset][-1]
        st["entry"] = self.closes[asset][-1]
        st["added"] = True
        st["stop"] = STOP
        st["was_probe"] = False

    def decide(self, asset, t):
        self.reconcile(asset)
        closes = self.closes[asset]
        if len(closes) <= N_HIGH:
            return ("hold", 0)
        st = self.state[asset]
        c = closes[-1]
        if st["in"]:
            st["peak"] = max(st["peak"], c)
            if c < st["peak"] * (1 - st["stop"]):
                if self.ledger.try_sell(asset, 100, t):
                    st["in"] = False
                    st["added"] = False
                    st["exit_price"] = c
                    return ("sell", 100)
                return ("hold", 0)
            if not st["added"] and c >= st["entry"] * (1 + ADD_THR):
                st["added"] = True
                if self.ledger.try_buy(asset, ADD_PCT, t):
                    return ("buy", ADD_PCT)
                return ("hold", 0)
            return ("hold", 0)
        high = max(closes[-N_HIGH - 1:-1])
        if c > high * (1 + BREAKOUT_THR):
            if self.ledger.try_buy(asset, BUY_PCT, t):
                st["in"] = True
                st["peak"] = c
                st["entry"] = c
                st["added"] = False
                st["stop"] = STOP
                st["size"] = BUY_PCT
                st["was_probe"] = False
                return ("buy", BUY_PCT)
            return ("hold", 0)
        if st["exit_price"] and not st["was_probe"] \
                and c > st["exit_price"] * (1 + REENTER_THR):
            if self.ledger.try_buy(asset, st["size"], t):
                st["in"] = True
                st["peak"] = c
                st["entry"] = c
                st["added"] = False
                st["stop"] = STOP
                st["was_probe"] = False
                st["exit_price"] = 0
                return ("buy", st["size"])
            return ("hold", 0)
        if self.step_index() >= PROBE_STEP \
                and self.ledger.filled_trades == 0 and not self.probe_done:
            best = None
            best_mom = None
            for other in ASSETS:
                v = self.closes[other]
                if len(v) <= PROBE_LOOKBACK:
                    continue
                mom = v[-1] / v[-1 - PROBE_LOOKBACK] - 1
                if best_mom is None or mom > best_mom:
                    best_mom = mom
                    best = other
            if best is None:
                best = "ETH"
            if asset == best:
                if self.ledger.try_buy(asset, PROBE_PCT, t):
                    st["in"] = True
                    st["peak"] = c
                    st["entry"] = c
                    st["added"] = True
                    st["stop"] = PROBE_STOP
                    st["size"] = PROBE_PCT
                    st["was_probe"] = True
                    self.probe_done = True
                    return ("buy", PROBE_PCT)
                return ("hold", 0)
            return ("hold", 0)
        return ("hold", 0)


def main():
    ledger = Ledger()
    strategy = Strategy(ledger)
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            asset = msg["asset"]
            t = int(msg["t"])
            open_price = int(msg["open"])
            close_price = int(msg["close"])
        except (KeyError, TypeError, ValueError):
            out.write(json.dumps({"action": "hold"}) + "\n")
            out.flush()
            continue
        if asset not in ASSETS:
            out.write(json.dumps({"action": "hold"}) + "\n")
            out.flush()
            continue
        ledger.note_time(t)
        dropped = ledger.apply_fills(asset, t, open_price)
        for dropped_asset, kind in dropped:
            if kind == "buy":
                strategy.reset_after_dropped_buy(dropped_asset)
            else:
                strategy.restore_after_dropped_sell(dropped_asset)
        ledger.latest[asset] = close_price
        strategy.closes[asset].append(close_price)
        action, pct = strategy.decide(asset, t)
        if action == "hold":
            out.write(json.dumps({"action": "hold"}) + "\n")
        else:
            out.write(json.dumps({"action": action, "pct": pct}) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
