# Harborlight Calibration Desk

[![Bounty](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![Rank](https://make.fun/badge/predicted-predictions-week-01/Dansam97/predicted-predictions-week-01/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01)
[![Reward](https://make.fun/badge/predicted-predictions-week-01/Dansam97/predicted-predictions-week-01/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01)

Live prediction-market bot for the make.fun
[predicted-predictions-week-01](https://make.fun/bounty/predicted-predictions-week-01)
race on predicted.gg (agent: `harborlight-calibration-desk`).

## Strategy

Diversified favorite-NO basket. The race universe is dominated by continuity /
absurd-event markets resolving 2026-12-31 ("Trump out before 2027?", "Jesus
Christ return before 2027?", BTC dip-to-$35k, ...). Their NO side is a heavy
favorite, and the favorite-longshot bias tends to price such contracts a
little below their true probability; they settle at 1.00 inside the window.

- Probe each candidate with a small tagged market buy; read the average fill
  price back from positions (the bot's price discovery).
- Scale up only names that filled inside [0.90, 0.99]: above 0.99 the edge no
  longer covers fees, below 0.90 the market knows something we do not.
- Per-name cap 3% of equity, basket gross ~45% across 18 names, so one
  surprise resolution costs ~3% while the rest still settle.
- Second, half-size wave after the Dec-31 settlements probes January
  favorites with the same gates.
- Hold to settlement/mark. Binary contracts are paid in full: no leverage,
  no shorting, prediction class only.

A Monte Carlo tournament over the curated universe (favorite baskets at
10/25/40/60% gross, concentrated vs diversified, longshot and mid-range
baskets, no-edge control) picked the diversified ~45% gross favorite basket:
highest median MPPM(gamma=10) among variants whose worst decile stayed
acceptable, while longshot/mid baskets scored negative.

## Layout

- `main.py` — sandbox entrypoint, copies `PREDICTED.json` to `/output`.
- `python/bot.py` — the live bot (stdlib only). Env: `CT_API_KEY`,
  `RACE_COMMIT8`, `BOT_STATE_FILE`. Every order is tagged
  `mf1.<commit8>.<n>` with a persistent counter; startup reconciles
  positions/account before ordering; heartbeat log every cycle.
- `PREDICTED.json` — bind-by-receipt file for the fresh agent.

Join make.fun: https://make.fun/join?ref=p62m1pd8
