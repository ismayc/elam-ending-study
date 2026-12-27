# Design

## Question

How would the Elam Ending have changed NBA and WNBA results over the last
three seasons? The true counterfactual is unobservable, because endgame
behavior changes once the clock turns off, so the study answers it in three
tiers, each with its own honest claim.

1. **Literal replay.** Walk each game's real play-by-play from the trigger and
   record which team reaches the target first. Claim: "under literal replay,
   X% of games flip." Not a counterfactual. **Note (November 28, 2026):**
   this was first called "a bound", but it bounds nothing: the data identify
   the leader's win rate under each rule, not how the two outcomes of one
   game pair up, and the replay is one such pairing (outside review, finding
   EE-1). The flip rate is now reported with the share of games the replay
   cannot decide and beside the independence reference below.
2. **Race to target.** Possession-level scoring distributions from
   clock-neutral play, then the exact probability that each team reaches the
   target first from each trigger state. Claim: how much Elam moves the
   leader's chance of winning, by margin at the trigger.
3. **Endgame audit.** Factual measures of the endgames Elam would remove:
   overtime, take fouls by the trailing team, the free-throw share of
   final-four-minute points, late decisions, and the real-clock length of the
   last two minutes.

## Decisions

Made by Chester Ismay on October 19, 2026, before any result was computed:

1. **Trigger:** the first dead ball with under 4:00 left in Q4 (TBT and CEBL
   style), in both leagues.
2. **Target:** leading score + 8 (the TBT rule). A tie at the trigger sets the
   target at the tied score + 8.
3. **Overtime games:** replayed from the Q4 trigger like every other game.
4. **Playoffs:** included. The NBA stats hosts did not answer from the
   machines used (October 19, 2026), so playoff rows come from the
   shufinskiy `nbastatsv3_po_*` archives (the same `PlayByPlayV3` rows), and
   the WNBA 2026 playoffs, absent from those archives, from the NBA's
   liveData feed (`events.parquet` carries a `feed` column). The 2026 WNBA
   Finals were still being played when the data was pulled. **Note
   (November 1, 2026):** the Finals ended October 31 in seven games; the six
   remaining games were fetched from the same feed and the 2026 WNBA
   postseason is complete (23 games).

## Definitions

- **Dead-ball event set** (`01_import.py`, `dead_ball` column): fouls,
  timeouts, violations, jump balls, substitutions (which happen only at dead
  balls), instant replays, ejections, and every turnover except "Bad Pass"
  and "Lost Ball", which are live-ball steals in both feeds (the
  out-of-bounds versions have their own subtypes). A made field goal does not
  trigger, since play continues without a whistle outside the last two
  minutes; whether TBT counts it is unverified. Turnovers come out 43% dead
  in V3 and 44% in liveData.
- **Trigger edge cases.** Events at exactly 4:00 do not count (strictly
  under). A game with no qualifying event under 4:00 triggers at the end of
  regulation; two blowouts did, with continuous play to the buzzer.
- **Unresolved replays.** If neither team reaches the target before the real
  game ends (overtime included), the replay is "unresolved" and reported as
  its own category, never assigned a winner.

## Tier 2 as built

`python/05_race_model.py`, mirrored in `R/05_race_model.R`. Possessions
alternate and score 0, 1, 2, 3, or 4+ points with clock-neutral
probabilities: Q1 to Q3 possessions starting with more than 60 seconds left,
Q4 possessions starting with more than 5:00 left, and not the first
possession of a period (`python/04_possessions.py`). Two versions:
league-season distributions for both teams, and team-adjusted (the offense's
and the opposing defense's distributions averaged). The ball at the trigger
goes to the team of the next shot, non-technical free throw, or turnover.
Playoff games use the regular-season distributions. Calibrated on 9,092
mid-game races (first dead ball under 6:00 of Q2 and Q3, target leader + 8),
because the NBA's real target-score games (All-Star exhibitions) are too few
and too unlike competitive play.

"Expected flips" (the sum over games of P(the real loser reaches the target
first)) treats the Elam ending as independent of the real one given the
trigger state, so it is a reference, not a forecast; the comparison that
holds up is the leader's win rate under the clock against the model's, by
trigger margin (`output/race_by_margin.csv`).

**Note (November 28, 2026), after an outside review:**

- The flip rate is not identified. Pairings consistent with the two win
  rates run from near zero flips (the Elam result follows the clock result
  whenever it can) to the independence reference; the literal replay is one
  pairing inside that range. Both the replay and the reference are on the
  page now.
- The calibration is in-sample: the league and team scoring distributions
  come from Q1 to Q3 possessions of the same regular-season games whose Q2
  and Q3 races calibrate the model, and each game contributes two dependent
  races. With 196,769 to 199,336 clock-neutral possessions per NBA season
  (`output/ppp_distributions.csv`) the league version leaks little; the team version leaks more. Unverified: a leave-one-season-out
  fit would measure it. The calibration intervals resample games, not races.
- `python/10_sensitivity.py` reruns tiers 1 and 2 with a target of plus 7
  and plus 9 and a trigger under 3:00 and 5:00, and `python/11_intervals.py`
  gives every headline number a game-level interval.
- The R pipeline now starts from the raw files (`R/01_import.R`,
  `R/04_possessions.R`), so the reconciliation also covers the import, the
  trigger, and the scoring distributions. Matching them exposed an unstable
  sort in `01_import.py`: rows sharing period, clock, and actionNumber (a
  block logged under its shot's number) could swap. The sort is now stable;
  no output table changed.

Road not taken: Monte Carlo simulation. The Python and R reconciliation
cannot pass with language-specific random streams, so tier 2 is an exact
dynamic program over (points needed by each team, possession).

## Data checks

Each check runs in `run_checks.sh`; each was shown to fail on an injected
error.

- **Final scores.** Every game's last play-by-play score must equal its
  LeagueGameLog final (4,866 of 4,866; 4,860 before the last six 2026 WNBA
  Finals games were added). Home and away are matched by team ID:
  a few neutral-site games list both teams with "@".
- **Endgame scores against a second feed.** The score at every clock instant
  from 5:00 of Q4 on is compared with the NBA liveData feed. Where they
  disagree, the game passes only if LeagueGameLog sides with V3 (two games,
  both liveData one point short).
- **Score stamps.** A forward fill of `PlayByPlayV3`'s score columns gives a
  wrong running score somewhere in about 6% of games. Three rules fix it,
  each pinned by a unit test: take scores only from made shots and free
  throws (Instant Replay rows carry a stale stamp); use a running maximum
  per team (free throws at one clock reading can be out of order); and let a
  scoring row set only its own team's score (a free-throw row can carry the
  other team's next score).
- **Possession scoring.** Points assigned to possessions must cover 99% of
  the points scored after each period's first possession (99.93% to 99.96%
  here). The first possession of each period is left out: the possession
  builds often name the wrong offense there, crediting the other team's
  baskets. Possessions with no field-goal attempt, turnover, or free-throw
  attempt (mostly 0:00 stubs) are dropped. Each scoring change is matched on
  its clock floored to whole seconds, because the builds floor their
  boundaries. Until October 19, 2026 the match used the unfloored clock and
  missed scoring at readings just under a boundary (coverage 99.4% to
  99.5%); the fix moved three published numbers by one in the last digit
  (the race model's prediction for the favorite 86.7% to 86.8%, the worst
  calibration bin 1.2 to 1.3 points, the WNBA regular-season leader rate
  under Elam 89.2% to 89.3%).
- **Padding.** Some archive rows carry right-padded event types ("Foul" plus
  spaces), which would miss every exact match; they are stripped.
- **Wall clock.** The real time at a game-clock reading is the last action
  at or above it plus the game time that ran since. Spans shorter than the
  game time or longer than an hour are feed faults and are left empty (3
  games).

## The final point (added December 8, 2026)

Question (Chester, December 6, 2026): in an Elam ending, how often is the
winning point a free throw? His prior: at least 25%.
`python/14_final_point.py`, mirrored in `R/14_final_point.R`.

**Sources.** Two kinds of real race to a target, both NBA and WNBA:

- **Replay:** the 3,005 games the tier 1 replay decides. These minutes were
  played to the clock, so fouling to stop it is in the data.
- **Mid-game races:** the 9,092 tier 2 calibration races (first dead ball
  under 6:00 of Q2 and of Q3, target leader + 8). Nobody fouls to stop the
  clock there, so they are the cleanest real races the data holds.
  Unverified: the team-foul bonus is likely off for part of many of these
  races and on through most of a real Elam ending, which would push a real
  ending toward more free throws. Counting each team's fouls in the period
  at every race start would check it.

**Definitions.**

- The final instant is the clock instant (period and clock reading) of the
  first event that puts a team at or past the target.
- Need is the target minus the winner's score at the last event before
  that instant: 1, 2, or 3+.
- The finish is read from the winner's scoring at that instant, not from
  one row. V3 can log an and-one's free throw before its basket with both
  points stamped on the free throw (0022301112, 0022500244), and can stamp
  two technical free throws on one row (0022400439). If the winner made a
  field goal there worth at least the need (3 when the description says
  "3PT", else 2), the basket ended it and the and-one free throw is never
  taken; otherwise a free throw did. "3PT" in the description matches a
  three-point jump in the running score on every made shot in both feeds
  except 43 rows with score-stamp faults (December 8, 2026).
- Overshoot is points past the target: the basket's value minus the need,
  or 0 for a free throw.
- Replay windows: target reached in Q4 with 1:00 or more left, in Q4's last
  minute, or in overtime. The clock table uses 30-second bins for the last
  2:00 and one bin for 2:00 to 4:00 (few games reach the target that early).

**Checks.** `--check` and `03_reconcile.py` each failed on one injected cell
in `final_point_summary.csv` and passed after the restore (December 8, 2026).
A second method rebuilt every running score from the shot rows (2 or 3 per
made shot, 1 per free throw without "MISS", a basket placed before free
throws at the same instant) instead of the feed's score stamps. It agreed on
12,093 of 12,097 races: mid-game free-throw share 17.99% against 18.01%,
replay 34.61% against 34.58%. The four differences are score-stamp faults.

**Real Elam games: not in the study yet.** TBT box scores on
tbt.prestosports.com carry full play-by-play with an "Elam Ending" period
for 2024 (63 games), 2025 (60), and 2026 (21); earlier seasons are not
hosted. The site's Terms of Use (last updated February 13, 2026) forbid
using "any robot, spider, or other automatic device" to access it without
prior written consent, so nothing was harvested. CEBL statistics come from
an API that refuses requests without the site's key. Chester decided on
December 8, 2026 to ask both for written consent, and both requests were
emailed that day; either joins the study if it says yes. NBA All-Star target-score games are excluded by Chester's
decision (December 8, 2026): exhibitions, not competitive play.

### Real Elam endings from TBT (added December 9, 2026)

TBT answered on December 8, 2026: "We consent." On December 9 Freddy
Stanley of TBT sent its Elam Ending All-Time Catalogue (634 rows, one per
ending, with the scorer and type of the final shot). Chester's decisions
that day:

- Sources: the catalogue for every TBT ending (2017 Jamboree, 2018 to
  2026) plus the 2024 to 2026 play-by-play, which checks the catalogue's
  shot types and adds the target, the points still needed, and the clock.
  Where both exist, the play-by-play finish is used.
- The catalogue's CEBL rows (2020-2021) are held out until TBT or CEBL
  says they may be used. All-Star rows stay excluded.
- Per-game rows are published with the scorer's name.
- Shot types map to three finishes by an explicit table in
  `python/15_tbt_catalogue.py`: free throw is ft; three and three-pointer
  are three; every made two (lay-up, dunk, floater, jumper, tip-in,
  goaltending, and the rest) is two. A spelling the table does not know
  stops the import.
- The catalogue was read from a PDF export. Later on December 9 Freddy
  sent the sheet as CSV and Excel, TBT rows only, and wrote that he would
  not make an assumption on the CEBL data, so the CEBL rows stay held out.
  The CSV agreed with the PDF parse on all 505 rows and every field. Two
  dates are typos in both, corrected openly by `DATE_FIXES`: row 402 reads
  7/23/22 under TBT 2023, and row 543 reads 7/24/24 between rows dated
  7/29/24 and 7/30/24 (TBT's play-by-play page for the game is dated July
  29, 2024). The import stays on the PDF (R reads the
  PDF on its own, so the two implementations stay independent) and the CSV
  became a gate in `15_tbt_catalogue.py --check`: a disagreement on any row
  or field fails it (proved by changing one shot type in a scratch copy).
  This replaces the earlier plan to switch the import to the spreadsheet.
- Play-by-play target: the page header's "Target Score" when present
  (2025, 2026), checked against the Elam-start leader + 8; in 2024 pages,
  which have none, leader + 8 at the first dead ball at or under 4:00 of
  the fourth quarter (or the start of the Elam period table). A game whose
  target fails the checks (winner's final reaches it and the loser's does
  not, no winner scoring after it, overshoot 0 to 2) is listed as
  `target_unclear`, keeps the catalogue's finish, and adds no need row.


## Second review fixes (December 25, 2026)

An outside review and a verifier checked the published story. Each finding
was checked against `output/` before any edit.

1. **Lead and hub card implied Elam saves the 10.2 minutes** (overclaim).
   The median is right (`output/endgame_summary.csv`), but the body already
   says the study does not estimate how long an Elam ending would take. The
   story's opening now says the rule would turn off the clock that drives
   today's endings and that the length of an Elam ending is not measured.
   The hub card in `report_builder.py` needs the same change; it is left to
   the tools repo.
2. **No source for TBT's rule, and early years may differ** (method). Added a
   `DATA_SOURCES.md` row citing ESPN (March 4, 2020) for leader + 8 at the
   first stoppage inside 4:00, and for TBT's 2020 bonus-foul rule (one free
   throw plus possession). The leader + 7 setting that secondary sources give
   for 2017 and 2018 could not be checked against a TBT rules page, so it is
   marked unverified. The story now says so beside the 505-game share and
   names the 82 catalogue games from those two years. It also names the
   bonus-foul rule as a difference between TBT and the NBA and WNBA races.
   Decision 2 above ("the TBT rule") is left as written; it describes the
   setting chosen on October 19, 2026. The share was not recomputed without
   2017 and 2018: that is a new cut, left to Chester.
3. **Stale counts in `DATA_SOURCES.md`** (nit). The liveData row now says 320
   games (the 297 archive games plus 23 WNBA 2026) with the November 1, 2026
   fetch, and the TBT play-by-play row gives the December 9, 2026 harvest
   (144 pages: 63, 60, and 21).
4. **Leader's-odds difference did not match the rounded rates** (nit). The
   tile and the body now give -0.16 points, computed from the unrounded
   rates (the tile says so), which agrees with the shown 90.7 and 90.6. The
   README table, which is generated by
   `python/07_report.py`, still shows -0.2 and was not changed.

### Second review fixes, round 2

A checker reviewed the round-one fixes and found two problems.

1. **Hub card not changed.** `report_builder.py` still says the
   clock-driven endings "go away" beside the 10.2-minute median. This repo
   does not edit the tools repo, so the card edit is still pending there;
   the story's lead is fixed.
2. **"Since 2020" overstated the source.** The only source for TBT's
   bonus-foul rule is ESPN of March 4, 2020, which supports "from 2020" but
   not that the rule still holds. The story now says "from 2020" and that no
   later TBT rules page was found, so the study does not confirm it still
   applies.

## TBT 2020 rule (December 27, 2026)

Decision implemented: Chester, December 27, 2026 ("Restate and push", record
in `../reviews/end-review-answers-2026-12-25.md`, "Fix batch follow-ups"):
restate the TBT result as 2020 to 2026, show 2017 to 2019 apart, and cite
TBT's confirmation of the rule. TBT wrote to Chester on December 27, 2026
that from 2020 a foul on the floor in the bonus during the Elam Ending gives
one free throw and the ball, that this should have meant fewer free-throw
finishes, and that the data should go back only to 2020 (`DATA_SOURCES.md`).

1. **New rows and table.** `python/16_tbt_final_point.py` and
   `R/16_tbt_final_point.R` add two scopes to the catalogue rows of
   `output/tbt_final_point_summary.csv`: `2020-2026` (the current rule, now
   the main TBT figure) and `2017-2019` (the earlier rule), each with its
   95% Wilson interval. The pooled `all` row stays as context in the table
   only. New `output/tbt_rule_difference.csv`: the 2020 to 2026 share minus
   the 2017 to 2019 share with the Newcombe hybrid score interval (method
   10, built in closed form from the two Wilson intervals, so R matches to
   1e-9). Both reconciled in `03_reconcile.py`.
2. **Numbers.** Old main figure: 93 of 505, 18.4% (15.3% to 22.0%). New
   main figure: 60 of 360, 16.7% (13.2% to 20.9%). Earlier rule: 33 of
   145, 22.8% (16.7% to 30.2%). Difference -6.1 points (-14.3 to +1.3): in
   the direction TBT expected, but not detectable in this data.
3. **Story.** The lead, the TBT section, the waffle caption (now 17 of 100
   for TBT), the by-year figure (one dashed line per rule period), the
   prior-check figure (rows TBT 2020 to 2026, TBT 2017 to 2019, TBT pbp
   2024 to 2026), and the "guess is too high" paragraph use the 2020 to 2026
   figure. The sentence saying no later TBT rules page confirmed the rule is
   replaced by TBT's confirmation. The leader + 7 note for 2017 and 2018
   stays unverified and now counts 82 of the 145 earlier games.
4. **Tests.** `tests/python/test_tbt_final_point.py` and
   `tests/R/test_tbt_final_point.R` (first R tests here, now run by
   `run_checks.sh`) check the period split, inclusive bounds, the period
   rows in the built summary, and the Newcombe interval against the
   published example (56/70 vs 48/80: 0.0524 to 0.3339). Eleven deliberate
   breaks in a scratch copy (six Python, five R) were all caught.
5. **Outside this repo.** The hub card and any hub or tools text that gives
   the 18.4% or 505-game TBT figure are left to the main session.
