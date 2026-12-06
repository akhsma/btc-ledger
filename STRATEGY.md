# Strategy: regime-aware dip-and-trend

The bot trades ETH, SOL and RAY against BTC on 15-minute candles. It starts
with 1 BTC of paper money, pays a 0.3% fee per fill, and every trade is at
least 20% of total holdings. Its score is final BTC times one minus the worst
drawdown, so the design optimises for gains **and** for shallow drawdowns: it
trades rarely, only on signals that clear the fee by a wide margin, and it
exits losing positions instead of riding them down.

## What it watches

Per asset it keeps the history of closes (as exact integers), its own
positions, pending fills, BTC balance and total holdings, all tracked exactly
as the replay defines them: an order fills at the open of the asset's next
candle, a buy's BTC leaves the balance only at the fill, and total holdings
are the BTC balance plus positions at their latest closes. No other data is
used: no volume (always 0), no clock, no network.

## Entries (per asset, independent)

1. **Deep-dip buy.** When the close falls 1.8% below the highest close of the
   last 24 candles, buy: 50% of total holdings outside an uptrend, 33% inside
   one. Crypto mean-reverts at this horizon (15-minute returns are negatively
   autocorrelated in the practice data), so a sharp dip is usually a better
   entry than a chase — but only a dip, not a collapse: the buy is blocked
   when the 48-candle return is below −3%, so the bot does not catch a real
   downtrend's knife.
2. **Pullback buy.** When the 24-candle return is above +1% (a trend is
   running) and the close is 1.2% below its 24-candle high, buy 33%. This is
   the entry that catches a rally early, on its first shallow pullback,
   instead of waiting for a deep dip that may never come.

The bot needs 49 candles of history before either entry can fire, so it holds
for the first ~12 hours of the window.

## Exits (per asset)

The regime is read off the 48-candle log return: above +2% is an uptrend,
anything else is chop.

- **In an uptrend, ride it.** The only exit is a trailing stop 3.5% below the
  highest close since entry. Pullbacks inside a rally are normal; selling
  them would churn the position away for 0.6% a round trip.
- **In chop, swing-trade it.** Sell the whole position when it is up 2% from
  entry, or when it falls 3% below its peak since entry. In a flat market
  small gains have to be banked, because they are usually given back.

## Position sizing and risk

- At most one position per asset; at most three positions, 33–50% of holdings
  each, so the bot is never more than fully invested and never levered.
- Every trade is 20% of holdings or more, as the rules require, and large
  enough that the 0.3% fee is small next to the move being chased (a 2%
  target against a 0.6% round-trip fee).
- The bot makes about ten filled trades per 288-step window. Fewer, larger,
  higher-conviction trades beat the kit's momentum baseline, which trades
  almost every candle and pays the fee 440 times.
- The worst drawdown is kept shallow by the exits: a position is never held
  through more than a 3–3.5% pullback from its peak, and the bot holds BTC
  (which cannot fall against itself) whenever it has no signal.

## Practice-window results (local replay, exact integer engine)

| | Score (BTC) | Final BTC | Worst drawdown | Trades |
|---|---|---|---|---|
| This bot, full window | 1.0700 | 1.0994 | 2.67% | 10 |
| This bot, first half | 1.0056 | 1.0147 | 0.90% | 5 |
| This bot, second half | 1.0654 | 1.0913 | 2.37% | 4 |
| Momentum baseline, full | 0.6209 | 0.7880 | 21.20% | 440 |
| Hold baseline, full | 1.0000 | 1.0000 | 0.00% | 0 |

The bot beats both baselines on the full window and on each half. The
parameters were chosen inside flat neighbourhoods (moving any one of them a
step changes the full-window score by less than 0.01), not at a sharp peak,
and the same rules beat hold and momentum on every shifted sub-window of the
practice data tested. The final window is recorded after entries close, so
nothing here is fitted to it.
