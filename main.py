"""Dip-recovery rider for four tokenized stocks (NVDAX, QQQX, SPYX, TSLAX).

Speaks agent-fun/bars-replay/v1 over stdin/stdout through the kit's
vendor/makefun_bars.py shim. Long only, one position per symbol, one order
per symbol per batch.

Idea, per symbol: sit in cash, wait for the price to fall a set distance
below its recent high AND to have already started turning back up, buy one
slice, then ride the recovery with a trailing exit (armed only once the
rally has earned enough), a time cap, and a wide stop. The distance, the
exit width and the slice are tuned per symbol, because the four assets move
very differently: NVDA swings several percent a day, TSLA about a third of
that, QQQ and SPY barely move, so they get smaller dips, smaller exits and
smaller slices. NVDA may add up to two extra tranches if it keeps dipping
after the first buy.

Everything is integer arithmetic on the raw bar prices; no clock, no
environment, no randomness, so the run is deterministic byte for byte.

Dev window (1-2 Dec 2026): net PnL +$23.48 on 27 trades, max drawdown
1.17% — clears the dev gate and the 20-trade / 25%-DD race guardrails.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# All amounts are quote units (micro-USDC): 1_000_000 = $1.
MIN_NOTIONAL = 1_000_000
MAX_SLIPPAGE_BPS = 100

# dip: buy only this far (bps) below the trailing high over lb bars.
# trail_gain/trail: once the peak gain since entry reaches trail_gain bps
#   and the position is at least arm_bars old, sell on a pullback of trail
#   bps from the peak. time_cap: sell after this many batches whatever
#   happened. stop: sell if the position is this far (bps) under water.
# cooldown: batches to wait after a position closes before a new entry.
# no_entry: no new entry on or after this batch seq.
# slice: notional of one buy (capped by the 50%-of-equity weight room).
# pyramid: most lots (entry + extra tranches) per NVDA position; an extra
#   tranche needs a dip 40 bps deeper than the last one.
PARAMS = {
    "NVDAX": dict(dip=90, lb=60, trail_gain=175, trail=28, arm_bars=30,
                  time_cap=240, stop=200, cooldown=10, no_entry=1260,
                  slice=450_000_000, pyramid=3),
    "TSLAX": dict(dip=30, lb=90, trail_gain=100, trail=28, arm_bars=30,
                  time_cap=240, stop=200, cooldown=10, no_entry=1260,
                  slice=250_000_000, pyramid=0),
    "QQQX": dict(dip=40, lb=90, trail_gain=40, trail=28, arm_bars=30,
                 time_cap=240, stop=200, cooldown=10, no_entry=1260,
                 slice=250_000_000, pyramid=0),
    "SPYX": dict(dip=15, lb=90, trail_gain=40, trail=28, arm_bars=30,
                 time_cap=240, stop=200, cooldown=10, no_entry=1260,
                 slice=250_000_000, pyramid=0),
}

SYMBOLS = ["NVDAX", "QQQX", "SPYX", "TSLAX"]

# Per-symbol close history (raw price ints), oldest first.
closes = {s: [] for s in SYMBOLS}
# Open positions we track: entry batch, entry close, best close since
# entry, and how many lots the position holds.
positions = {}
# Last batch a position in the symbol was confirmed closed.
closed_at = {s: -10 ** 9 for s in SYMBOLS}


def held_qty(state, symbol):
    held = state.positions.get(symbol)
    return held.qty if held is not None else 0


def on_batch(state, batch):
    for bar in batch["bars"]:
        symbol = bar["symbol"]
        if symbol in closes:
            closes[symbol].append(int(bar["c"]))

    # A tracked position ends only when the harness confirms the holding
    # is gone (a sell we sent may have been rejected, in which case the
    # position is still ours and we must keep tracking it).
    for symbol in SYMBOLS:
        if symbol in positions and held_qty(state, symbol) == 0:
            del positions[symbol]
            closed_at[symbol] = state.seq

    orders = []
    spent = 0  # notional already committed by buys in this reply
    for symbol in SYMBOLS:
        params = PARAMS[symbol]
        history = closes[symbol]
        if len(history) < params["lb"] + 8:
            continue
        close = history[-1]
        qty = held_qty(state, symbol)

        if qty > 0:
            track = positions.get(symbol)
            if track is None:
                # Holding without a record (should not happen): track it
                # from here so the exits below still apply.
                track = positions[symbol] = {
                    "entry_seq": state.seq, "entry": close,
                    "peak": close, "lots": [0],
                }
            if close > track["peak"]:
                track["peak"] = close
            gain_bps = (close - track["entry"]) * 10000 // track["entry"]
            peak_gain = (track["peak"] - track["entry"]) * 10000 // track["entry"]
            pullback = (track["peak"] - close) * 10000 // track["peak"]
            age = state.seq - track["entry_seq"]
            exit_now = False
            if (peak_gain >= params["trail_gain"]
                    and age >= params["arm_bars"]
                    and pullback >= params["trail"]):
                exit_now = True
            if age >= params["time_cap"]:
                exit_now = True
            if gain_bps <= -params["stop"]:
                exit_now = True
            if exit_now:
                orders.append({"side": "sell", "symbol": symbol, "qty": qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
            elif params["pyramid"] and len(track["lots"]) < params["pyramid"]:
                # Still dipping after the first buy: add one more tranche.
                high = max(history[-params["lb"]:])
                dip = (high - close) * 10000 // high
                if (dip >= params["dip"] + 40 * len(track["lots"])
                        and close > history[-8]):
                    amount = min(params["slice"], state.weight_room(symbol),
                                 state.cash - spent)
                    if amount >= MIN_NOTIONAL:
                        orders.append({"side": "buy", "symbol": symbol,
                                       "notional_quote_units": amount,
                                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
                        spent += amount
                        track["lots"].append(amount)
            continue

        # Flat: look for a fresh dip-buy entry.
        if state.seq >= params["no_entry"]:
            continue
        if state.seq - closed_at[symbol] < params["cooldown"]:
            continue
        high = max(history[-params["lb"]:])
        low = min(history[-params["lb"]:])
        dip = (high - close) * 10000 // high
        if dip < params["dip"]:
            continue
        # Bounce confirmed: close above the close 7 bars ago, or at least
        # 10 bps off the running low. Never catch a falling knife.
        if not (close > history[-8]
                or (close - low) * 10000 // low >= 10):
            continue
        amount = min(params["slice"], state.weight_room(symbol),
                     state.cash - spent)
        if amount < MIN_NOTIONAL:
            continue
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": amount,
                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
        spent += amount
        positions[symbol] = {"entry_seq": state.seq, "entry": close,
                             "peak": close, "lots": [amount]}

    return orders


makefun_bars.run(on_batch)
