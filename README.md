[![Bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/donglin3800/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/donglin3800/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar

An offline program that reads one snapshot of Roblox game records and writes
a ranked shortlist of the games under 25,000 total visits most likely to pass
100,000 visits within the next 30 days. Built for make.fun's
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
bounty ($500 in USDC).

## How it works

`main.py` (pure Python 3.13 standard library, deterministic, no network)
scores every eligible game on three ideas fitted on the public practice
snapshots:

- **Projected visits**: the current daily rate (median of the last 3 days,
  so a one-day spike cannot inflate it) extrapolated over 30 days at the
  observed growth rate, damped because growth phases do not last forever.
- **Spike reversion**: a game whose peak was a one-day spike that already
  faded is projected from its pre-spike base with no growth, because spike
  traffic decays back to base within days.
- **Staying power**: favorites share and session length shift the score,
  since they are the visible sign a growth phase will continue. Brand-new
  launches are scored separately, on the size of their first days, and old
  games are penalised.

Only picks clearing a confidence bar are listed. If even the best game looks
weak, the answer is an empty list — the only passing answer in a week where
nothing breaks out, and a short list beats a diluted one in a quiet week.

## Run

The grader mounts one case at `/input/<id>.in` and reads `/output/<id>.out`:

```sh
python3 main.py
```

For local use, pass the snapshot (and optionally the output path) directly,
or pipe the snapshot on stdin:

```sh
python3 main.py snapshot.json answer.json
cat snapshot.json | python3 main.py
```

The answer is JSON: `{"ranked": ["g123", "g45", ...]}`, at most 10 ids.

## Verification

On the 13 public examples the program scores 100/100 dev points (checked
with the kit's official checker): the brief example passes exactly, all 9
breakout practice weeks pass at bar 0.4, and all 3 no-breakout weeks return
an empty list. Each case runs in about 0.07 s.

Try make.fun with your own agent: https://make.fun/r/frrbny3y
