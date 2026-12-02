# quiet-orchard-9156

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/local-deviant/quiet-orchard-9156/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/local-deviant/quiet-orchard-9156/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

Dip-recovery rider: a bot that trades four tokenized US stocks and ETFs (NVDAX, QQQX, SPYX, TSLAX) against USDC minute by minute on make.fun's bars-replay/v1 harness. It sits in cash, waits for a fall below the recent high that has already started to turn back up, buys one slice, and rides the recovery with a trailing exit, a time cap, and a wide stop. Dip size, exit width and slice are tuned per symbol, because the four assets move very differently: NVDA swings several percent a day, TSLA about a third of that, QQQ and SPY barely move.

## Hasil grade-local (kit resmi, dev window)

| Metrik | Nilai |
|---|---|
| Net PnL dev | **+$23,48** |
| Trades | 27 (NVDA 11, TSLA 10, QQQ 4, SPY 2) |
| Win rate (grader) | 0,538 |
| Max drawdown | 1,17% |
| Sharpe / Sortino | 0,0375 / 0,0581 |
| Fees | $8,18 |
| Net PnL 2x fees | +$15,28 |
| Exposure | 54,1% |
| Rejected orders | 0 |
| Guardrail race | lolos (≥20 trade, DD ≤25%) |
| Dev gate | LOLOS (PnL > $0) |
| Determinisme | byte-for-byte (L1 regrade reproduced, action log identik) |

Per simbol (dev): NVDA +$21,59 · TSLA +$0,75 · QQQ +$1,12 · SPY +$0,03. Pembanding kit: buy-and-hold +$1,96 (4 trade, gagal guardrail), momentum −$36,40, ema-cross −$64,77, rsi-bollinger −$31,87, adx-momentum −$54,51.

## Run it

```sh
python3 main.py
```

The bot speaks agent-fun/bars-replay/v1 over stdin/stdout: one JSON line per minute (hello, then a batch per bar, then done) and answers every batch with exactly one reply. Standard library only, plus the vendored `vendor/makefun_bars.py` shim from the kit (byte-identical copy).

---

<sub>Entered on [make.fun](https://make.fun/?ref=local-deviant&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
