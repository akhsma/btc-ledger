# btc-ledger: a regime-aware dip-and-trend bot for ETH / SOL / RAY quoted in BTC.
#
# Strategy (see STRATEGY.md for the full description):
#   - Two entries per asset. A deep-dip buy when the close falls 1.8% below its
#     24-candle high (50% of holdings outside an uptrend, 33% inside one), and a
#     shallow pullback buy when the 24-candle return is above +1% and the close
#     is 1.2% below its 24-candle high (33%).
#   - Regime exits. In an uptrend (48-candle log return above +2%) a position is
#     ridden with a 3.5% trailing stop. Outside an uptrend it is a swing trade:
#     take profit at +2% from entry or stop out 3% below the peak since entry.
#   - A deep-dip buy is blocked when the 48-candle return is below -3%, so the
#     bot does not catch a falling knife in a real downtrend.
#
# The protocol (agent-fun/btc-ledger/v1): one JSON candle line on stdin, exactly
# one JSON decision line on stdout, read until end of input, then exit. Prices
# are decimal integer strings in pBTC per whole unit; every amount is an exact
# Python int. Signals use floats (log returns) only for comparisons, never for
# money. Deterministic: no randomness, no clock, no I/O besides stdin/stdout.
#
# Accounting mirrors the replay rules exactly, so the bot always knows what it
# holds: an order decided on a line fills at the open of that asset's next
# candle (the next line exactly 15 minutes later); a buy's BTC leaves the
# balance only at the fill; a sell's proceeds arrive at the fill. Total
# holdings E are the BTC balance plus every position at its latest close.

import json
import math
import sys

STEP_MS = 15 * 60_000
PBTC_PER_BTC = 10 ** 12
QTY_PER_UNIT = 10 ** 12
START_PBTC = PBTC_PER_BTC
FEE_NUM = 9970  # 0.3% fee: keep 9970/10000
FEE_DEN = 10000

ASSETS = ("ETH", "SOL", "RAY")

# --- strategy parameters (tuned on the practice window, chosen for robustness:
#     every parameter sits inside a flat neighbourhood on the full window and on
#     each half, not on a knife-edge peak) ---
HIGH_N = 24            # rolling-high window (candles) for dip entries
DIP_DEEP = 0.018       # deep-dip entry: 1.8% below the 24-candle high
DIP_SHALLOW = 0.012    # pullback entry: 1.2% below the 24-candle high
TREND_ENTRY_N = 24     # window for the pullback entry's trend check
TREND_ENTRY_THR = 0.01  # pullback entry needs a 24-candle return above +1%
PCT_TREND = 33         # size of a trend-regime / pullback buy (% of holdings)
PCT_CHOP = 50          # size of a deep-dip buy outside an uptrend
TREND_N = 48           # window for the regime check
TREND_THR = 0.02       # uptrend when the 48-candle log return exceeds +2%
CHOP_TARGET = 0.02     # swing-trade profit target: +2% from entry
CHOP_STOP = 0.03       # swing-trade stop: 3% below the peak since entry
TREND_STOP = 0.035     # uptrend trailing stop: 3.5% below the peak
DOWN_FLOOR = -0.03     # block deep-dip buys when the 48-candle return is below -3%

HOLD = {"action": "hold"}


def value(qty, price):
    """pBTC that qty (in 10^-12 units) is worth at price (pBTC per whole unit)."""
    return (qty * price) // QTY_PER_UNIT


def after_fee(x):
    return (x * FEE_NUM) // FEE_DEN


class Ledger:
    """The bot's own books: balances, positions, pending fills, price history."""

    def __init__(self):
        self.btc = START_PBTC
        self.qty = {a: 0 for a in ASSETS}
        self.latest = {}          # asset -> latest close (int pBTC)
        self.pending = {}         # asset -> (side, amount, t decided); amount is
                                  # spend for a buy, quantity for a sell
        self.hist = {a: [] for a in ASSETS}   # closes, oldest first
        self.pos = {a: {"peak": 0, "entry": 0} for a in ASSETS}

    def equity(self):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[a])
        return e

    def on_line(self, asset, t, open_, close):
        """Apply this asset's pending fill (it filled at this candle's open when
        this line is exactly one step after the decision), then record the close."""
        p = self.pending.get(asset)
        if p is not None:
            side, amount, t_dec = p
            if t == t_dec + STEP_MS:
                if side == "buy":
                    q = (after_fee(amount) * QTY_PER_UNIT) // open_
                    if q > 0:
                        self.btc -= amount
                        self.qty[asset] += q
                        # Cost basis is the fill price (this candle's open),
                        # not the decision-time close: exits are measured
                        # from what the position actually cost.
                        self.pos[asset]["entry"] = open_
                        self.pos[asset]["peak"] = open_
                else:
                    self.btc += after_fee(value(amount, open_))
                    self.qty[asset] -= amount
            # Either way the order is settled now: filled, or rejected because
            # the asset had no candle at the next step.
            del self.pending[asset]
        self.latest[asset] = close
        self.hist[asset].append(close)

    def try_buy(self, asset, pct):
        """Record a buy if the replay would accept it; otherwise hold."""
        e = self.equity()
        want = (e * pct) // 100
        waiting = sum(v[1] for v in self.pending.values() if v[0] == "buy")
        if want <= 0 or want > self.btc - waiting:
            return HOLD
        self.pending[asset] = ("buy", want, self._t)
        return {"action": "buy", "pct": pct}

    def try_sell(self, asset, pct):
        """Record a sell if the replay would accept it; otherwise hold."""
        e = self.equity()
        want = (e * pct) // 100
        selling = sum(v[1] for k, v in self.pending.items()
                      if v[0] == "sell" and k == asset)
        left = self.qty[asset] - selling
        if left <= 0:
            return HOLD
        q = (want * QTY_PER_UNIT) // self.latest[asset]
        if q == 0:
            return HOLD
        self.pending[asset] = ("sell", q if q < left else left, self._t)
        return {"action": "sell", "pct": pct}


def decide(book, asset, t, close):
    """The decision for one candle line. `book` already absorbed the line."""
    h = book.hist[asset]
    pos = book.pos[asset]
    book._t = t
    if len(h) < max(HIGH_N, TREND_N, TREND_ENTRY_N) + 1:
        return HOLD
    held = book.qty[asset] > 0
    # Regime: uptrend when the 48-candle log return clears +2%.
    tr48 = math.log(close / h[-TREND_N - 1])
    trend = tr48 > TREND_THR
    if held:
        if close > pos["peak"]:
            pos["peak"] = close
        if trend:
            # Ride the trend; exit only on a 3.5% pullback from the peak.
            if pos["peak"] > 0 and close <= pos["peak"] * (1 - TREND_STOP):
                pos["peak"] = 0
                pos["entry"] = 0
                return book.try_sell(asset, 100)
        else:
            # Swing trade: bank +2% from entry, or stop 3% under the peak.
            if pos["entry"] > 0 and close >= pos["entry"] * (1 + CHOP_TARGET):
                pos["peak"] = 0
                pos["entry"] = 0
                return book.try_sell(asset, 100)
            if pos["peak"] > 0 and close <= pos["peak"] * (1 - CHOP_STOP):
                pos["peak"] = 0
                pos["entry"] = 0
                return book.try_sell(asset, 100)
        return HOLD
    # Flat: look for an entry.
    high = max(h[-HIGH_N - 1:])
    tr24 = math.log(close / h[-TREND_ENTRY_N - 1])
    deep = close <= high * (1 - DIP_DEEP)
    if deep and tr48 < DOWN_FLOOR:
        # A real downtrend: do not catch the knife.
        deep = False
    if deep:
        pos["peak"] = close
        pos["entry"] = close
        return book.try_buy(asset, PCT_CHOP if not trend else PCT_TREND)
    if tr24 > TREND_ENTRY_THR and close <= high * (1 - DIP_SHALLOW):
        pos["peak"] = close
        pos["entry"] = close
        return book.try_buy(asset, PCT_TREND)
    return HOLD


def parse_line(line):
    """Parse one candle line; returns (asset, t, open, close) or None."""
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(c, dict):
        return None
    asset, t = c.get("asset"), c.get("t")
    open_, close = c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return None
    if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
            and isinstance(close, str) and close.isascii() and close.isdigit()):
        return None
    if len(open_) > 20 or len(close) > 20:
        return None
    return asset, t, int(open_), int(close)


def main():
    book = Ledger()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        parsed = parse_line(line)
        if parsed is None:
            out.write(json.dumps(HOLD, separators=(",", ":")) + "\n")
            out.flush()
            continue
        asset, t, open_, close = parsed
        book.on_line(asset, t, open_, close)
        d = decide(book, asset, t, close)
        out.write(json.dumps(d, separators=(",", ":")) + "\n")
        out.flush()


main()
