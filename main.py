"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot of game records and writes a ranked shortlist of the
eligible games (under 25,000 total visits) most likely to reach 100,000
visits within the next 30 days.

Grader contract (see the competition RULES.txt): the snapshot is mounted at
/input/<id>.in and the answer is written to /output/<id>.out. For local use
the program also accepts an input path (and optional output path) as
arguments, or reads stdin and writes stdout when no file is mounted.

Scoring idea, fitted on the 12 public practice snapshots:
  * A breakout needs roughly +75k visits in 30 days, so a game must have a
    high current daily rate AND keep growing. The current rate is estimated
    robustly (median of the last 3 days) so a one-day spike cannot inflate it.
  * Growth is the log ratio of the second half's median daily visits to the
    first half's. Projected 30-day visits extrapolate that growth with a
    decay factor, because growth phases do not last forever.
  * A one-day spike that already faded is the main trap: when the peak is
    far above the pre-spike base and is not today, the game is projected
    from its base level with no growth, because spike traffic decays back
    to base within days.
  * Staying power (favorites share and session length) is the only visible
    sign a growth phase will continue, so it shifts the score up or down.
  * Brand-new launches (a few days of history) are a separate regime: they
    either explode or fizzle, and their only signal is the size of their
    first days, so they are scored on their last day alone, on a scale that
    keeps them from crowding out steady growers.
  * Old games (released long ago) almost never break out, so age past 45
    days is penalised.
  * Only picks clearing a confidence bar are listed, and if even the best
    game looks weak the answer is empty: in a week where nothing breaks
    out, an empty list is the only passing answer, and in a quiet week a
    short list with the right game on top beats a long diluted one.
"""

import json
import math
import os
import statistics
import sys

# --- tuned constants (fitted on the public practice snapshots) ---
W_COVER = 2.0      # weight on log(projected 30-day visits / visits still needed)
GROWTH_DECAY = 0.8  # how much of the observed daily growth rate survives
W_FAV = 0.5        # weight on log(favorites share / 0.05)
W_SESS = 0.6       # weight on (session minutes - 13) / 10
W_AGE = 0.5        # penalty for age past 45 days
W_LEVEL = 0.3      # weight on log10(current daily rate)
LAUNCH_BASE = -0.5  # launch-regime intercept
LAUNCH_W = 0.3     # launch-regime weight on log(last day / 200)
PICK_MIN = 1.0     # a pick must score at least this
GATE = 2.0         # the best game must score at least this, else answer []
MAX_PICKS = 10
ELIGIBLE_VISITS = 25000
TARGET_VISITS = 100000
FORECAST_DAYS = 30


def median(values):
    return statistics.median(values) if values else 0.0


def log_ratio(a, b):
    """log(a / b) guarded against zeros; 0 when either side is not positive."""
    if a > 0 and b > 0:
        return math.log(a / b)
    return 0.0


class Game(object):
    """Per-game features, computed once from the raw record."""

    def __init__(self, record):
        daily = list(record.get("daily_visits") or [])
        self.id = record.get("id")
        self.visits = int(record.get("visits") or 0)
        self.age = int(record.get("days_since_release") or 0)
        self.fav = (record.get("favorites") or 0) / self.visits if self.visits else 0.0
        self.sess = float(record.get("avg_session_min") or 0.0)
        self.need = TARGET_VISITS - self.visits
        self.daily = daily
        self.n = len(daily)
        self.nonzero = [v for v in daily if v > 0]
        self.nz = len(self.nonzero)
        self.last = daily[-1] if daily else 0

        half = max(1, self.n // 2)
        med_last = median(daily[-half:]) if daily else 0.0
        med_first = median(daily[:half]) if daily else 0.0
        self.growth = log_ratio(med_last, med_first) / half if half else 0.0
        self.med7 = median(daily[-7:]) if daily else 0.0
        # Robust current daily rate: median of the last three days.
        self.level = median(daily[-3:]) if daily else 0.0
        # Short-term momentum: last day against the day three steps back.
        self.mom3 = 0.0
        if self.n >= 4:
            self.mom3 = (math.log1p(daily[-1]) - math.log1p(daily[-4])) / 3.0
        self.peak = max(daily) if daily else 0
        self.peak_age = (self.n - 1) - daily.index(self.peak) if daily else 0
        self.spike = (self.peak / self.med7) if self.med7 > 0 else 0.0

    @property
    def is_launch(self):
        """A game only a few days old with only a few days of history."""
        return self.nz <= 4 and self.age <= 4 and self.last >= 200


def retention_terms(game, sess_cap=30.0):
    """Staying-power shift: favorites share and session length."""
    fav_term = W_FAV * math.log(max(game.fav, 0.005) / 0.05)
    sess_term = W_SESS * (min(game.sess, sess_cap) - 13.0) / 10.0
    return fav_term + sess_term


def score_launch(game):
    """New launches: score on the size of their first days alone."""
    score = LAUNCH_BASE + LAUNCH_W * math.log(game.last / 200.0)
    # Launches have almost no history, so cap the session term lower:
    # a long session on a one-day-old game is weak evidence.
    score += retention_terms(game, sess_cap=20.0)
    return score


def score_grower(game):
    """Established games: project 30-day visits from rate and growth."""
    level = game.level
    if level <= 0:
        return None
    growth = max(0.0, min(0.25, game.growth))
    if game.mom3 < 0:
        # Recent days are falling: the growth phase is ending.
        growth *= max(0.0, 1.0 + game.mom3 / 0.15)
    spiked = game.peak_age >= 1 and (
        game.spike > 3.0 or game.peak > 2.0 * max(game.last, 1)
    )
    if spiked:
        # A faded one-day spike: traffic reverts to its pre-spike base.
        level = game.med7
        growth = 0.0
    if level <= 0:
        return None
    g_eff = growth * GROWTH_DECAY
    if abs(g_eff) < 1e-9:
        projected = level * FORECAST_DAYS
    else:
        projected = level * (math.exp(g_eff * FORECAST_DAYS) - 1.0) / g_eff
    cover = projected / game.need if game.need > 0 else 99.0
    score = W_COVER * math.log(max(cover, 1e-3))
    score += retention_terms(game)
    if game.age > 45:
        score -= W_AGE * min((game.age - 45) / 60.0, 1.0)
    score += W_LEVEL * math.log(max(level, 1.0)) / math.log(10)
    return score


def rank_games(games):
    """Return the ranked list of game ids, possibly empty."""
    scored = []
    for game in games:
        if game.visits >= ELIGIBLE_VISITS:
            continue
        if game.is_launch:
            score = score_launch(game)
        else:
            score = score_grower(game)
        if score is None:
            continue
        scored.append((score, game.id))
    # Highest score first; id breaks ties deterministically.
    scored.sort(key=lambda item: (-item[0], item[1]))
    if not scored or scored[0][0] < GATE:
        return []
    return [gid for score, gid in scored if score >= PICK_MIN][:MAX_PICKS]


def load_snapshot(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def find_case_files():
    """Locate the mounted case: /input/<id>.in -> /output/<id>.out."""
    input_dir = "/input"
    if not os.path.isdir(input_dir):
        return None, None
    names = sorted(
        name for name in os.listdir(input_dir) if name.endswith(".in")
    )
    if not names:
        return None, None
    name = names[0]
    return (
        os.path.join(input_dir, name),
        os.path.join("/output", name[:-3] + ".out"),
    )


def main(argv):
    if len(argv) > 1:
        input_path = argv[1]
        output_path = argv[2] if len(argv) > 2 else None
    else:
        input_path, output_path = find_case_files()
        if input_path is None:
            # Fallback: read the snapshot from stdin, write to stdout.
            data = json.loads(sys.stdin.read())
            games = [Game(record) for record in data.get("games", [])]
            sys.stdout.write(json.dumps({"ranked": rank_games(games)}) + "\n")
            return 0
    snapshot = load_snapshot(input_path)
    games = [Game(record) for record in snapshot.get("games", [])]
    answer = json.dumps({"ranked": rank_games(games)})
    if output_path:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            handle.write(answer + "\n")
    else:
        sys.stdout.write(answer + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
