# Pump Flow Scalper (Dec 16)

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/Capybaraooz/pump-flow-scalper-dec16/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/Capybaraooz/pump-flow-scalper-dec16/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911)

Deterministic paper-trading bot for make.fun's pump.fun 6-hour replay,
ranked by net PnL. Paper money only; no real funds traded.

## Strategy

Most new bonding-curve coins fade. This bot only spends after the tape
confirms demand:

- **Entry** — within about 16 minutes of creation, at least 10 trades
  from at least 5 distinct buyers, buy flow at least 2x sell flow,
  price up 25%–160% from first seen, and 3–60 SOL of real quote
  reserves. Candidates rank by log price rise plus capped flow
  imbalance plus buyer diversity. Stake is 0.05 SOL.
- **Exits** — take profit at +38%, stop loss at -20%, a trailing exit
  15% below the peak once up 22%, or a roughly 24-minute time stop.
  Positions are always sold whole.
- **Guardrails** — tiny stakes against the bankroll, at most the
  harness position cap, and a relaxed late mode after about 3 hours
  secures at least twenty-eight distinct-coin round trips.
- **Determinism** — no clock, environment, or randomness; ties break
  by mint address, so both replay executions emit identical orders.

## Layout

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bot.py` — the make.fun replay protocol shim from the kit
- `screenshot.png` — strategy summary card

Entry for: https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911
