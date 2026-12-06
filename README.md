# btc-ledger

[![make.fun · BTC Ledger: Trade 3 Assets, Keep the Most BTC](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/akhsma/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/akhsma/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

**btc-ledger — a regime-aware dip-and-trend bot.** An original entry for
make.fun's **u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4** bounty
("BTC Ledger: Trade 3 Assets, Keep the Most BTC").

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY against
BTC on 15-minute candles, scored on the BTC it finishes with times one minus
its worst drawdown. It reads one candle line on stdin and answers each with
exactly one decision (`hold`, or `buy`/`sell` with a percent of total
holdings), tracking its own positions, pending fills, BTC balance and total
holdings with exact integer arithmetic, mirroring the replay rules: orders
fill at the next candle's open with a 0.3% fee.

The strategy (see `STRATEGY.md`) is two entries and two exits, per asset:

- **Deep-dip buy** — the close falls 1.8% below its 24-candle high: buy 50%
  of holdings outside an uptrend, 33% inside one. Blocked when the
  48-candle return is below −3%, so it never catches a real downtrend's knife.
- **Pullback buy** — the 24-candle return is above +1% and the close is 1.2%
  below its 24-candle high: buy 33%, catching a rally on its first shallow
  pullback.
- **In an uptrend** (48-candle return above +2%) a position is ridden with a
  3.5% trailing stop. **In chop** it is a swing trade: sell at +2% from entry
  or 3% below the peak since entry.

It trades rarely — about ten filled trades per 288-step window — because each
fill costs 0.3% and the score punishes drawdowns. On the practice window it
scores 1.0700 BTC (final 1.0994 BTC, worst drawdown 2.67%), beating the kit's
momentum baseline (0.6209) and the hold baseline (1.0000) on the full window
and on each half.

## Run it

```sh
python3 main.py < candles.ndjson
```

`main.py` (Python 3.13, standard library only) reads candle lines on stdin —
`{"asset":"ETH","t":<close ms>,"open":"…","high":"…","low":"…","close":"…","volume":"0"}`
with prices as decimal integer strings in pBTC — and writes one decision line
per candle on stdout, then exits at end of input. It is deterministic, makes
no network access, and reads no files.

## Layout

- `main.py` — the bot
- `STRATEGY.md` — how the bot decides
- `LICENSE` — MIT

---

<sub>Entered on [make.fun](https://make.fun/?ref=vxe4s4ah&utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
