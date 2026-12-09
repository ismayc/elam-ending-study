# Elam Ending study

How would the Elam Ending have changed NBA and WNBA results? This study
replays the last three seasons of each league (NBA 2023-24 to 2025-26, WNBA
2024 to 2026, regular season and playoffs) under the TBT rule: at the first
dead ball with under 4:00 left in the fourth quarter, the clock turns off and
the first team to reach the leading score plus 8 wins.

The true counterfactual is unobservable, because teams would play
differently without a clock, so the question is answered three ways: a
literal replay of the real play-by-play (one reading of the rule, not a
bound), an exact model of the race to the target (a forecast, calibrated on
real races inside games), and a factual audit of the clock-driven endings
the rule would remove. How many winners the rule would change is not
identified by this data; the results give the replay rate beside the rate
the model implies if the Elam ending were independent of the real one.

Design, decisions, and data checks: `docs/design.md`. Data sources and
licenses: `DATA_SOURCES.md`. Family page:
https://ismayc.github.io/elam-ending-study/

<!-- terms -->
> **Terms used in this analysis.** Dotted-underlined terms anywhere below repeat these definitions on hover ([full glossary](https://github.com/ismayc/basketball-data-science/blob/main/docs/glossary.md)).
>
> *(no specialized metric terms in this document)*
<!-- /terms -->

## Results

<!-- gen:results -->
Coverage: 4,866 games, every regular-season game of NBA 2023-24 to 2025-26 and WNBA 2024 to 2026 plus every playoff game played (320 games, including 23 from the 2026 WNBA playoffs, complete since the fetch after the Finals). Each tier is computed in Python and again in R, each starting from the raw play-by-play, liveData, and game-log files, and the two agree on every cell (bootstrap interval endpoints, which use random draws, within 10% of the interval's width). Intervals are 95% and resample whole games: Wilson for rates of games, a game bootstrap for the rest (`output/intervals.csv`).

**Tier 1, literal replay.** Each game's real play-by-play, read under the Elam rule from the trigger on.

| League | Games | Winner changes (95% interval) | Neither team reaches the target | Winner changes among decided games |
|---|---|---|---|---|
| NBA regular season | 3,690 | 111 (3.0%; 2.5 to 3.6) | 1,393 (38%) | 4.8% (4.0 to 5.8) |
| NBA playoffs | 251 | 10 (4.0%; 2.2 to 7.2) | 101 (40%) | 6.7% (3.7 to 11.8) |
| WNBA regular season | 856 | 26 (3.0%; 2.1 to 4.4) | 332 (39%) | 5.0% (3.4 to 7.2) |
| WNBA playoffs | 69 | 3 (4.3%; 1.5 to 12.0) | 35 (51%) | 8.8% (3.0 to 23.0) |

One reading of the rule, not a forecast and not a bound: the real teams played to the clock. Unresolved games are ones where the leader added fewer than 8 points before the buzzer. The data identify how often the leader wins under each rule, not how the two results of one game pair up, so the number of winners Elam would change is not identified. If the Elam ending were independent of the real one given the trigger state, the race model's expected rate is 14.5% of NBA regular-season games (13.8 to 15.2); if the Elam result followed the real one whenever it could, it would be near zero. The replay rate also moves with the rule: with the trigger under 3:00 it is 1.7% of NBA regular-season games and under 5:00 4.5%, while the undecided share goes from 66% to 19% (`output/sensitivity.csv`).

**Tier 2, race to the target.** An exact model of the race from each game's trigger, built from clock-neutral points per possession. On 9,092 real races to leader + 8 in the second and third quarters it predicted 86.8% for the favorite against 86.2% observed (largest bin gap 1.33 points; Brier 0.098 against 0.119 for a constant rate). The prediction is above the observed rate in 6 of 6 bins (sign test p = 0.03); the overall gap is 0.6 points (-0.1 to +1.2). The check is in-sample: the races come from the games whose possessions set the scoring rates.

| League | Leader at the trigger wins, clock (real) | Leader wins, Elam (model) | Elam minus clock, points (95% interval) |
|---|---|---|---|
| NBA regular season | 90.7% | 90.6% | -0.2 (-1.0 to +0.7) |
| NBA playoffs | 88.2% | 90.4% | +2.2 (-1.3 to +6.0) |
| WNBA regular season | 90.0% | 89.3% | -0.8 (-2.6 to +1.1) |
| WNBA playoffs | 80.9% | 86.2% | +5.4 (-2.5 to +14.0) |

In the regular season the difference is not distinguishable from zero in this data in either league. The intervals hold the model's probabilities fixed. The near tie is specific to the TBT settings: with the trigger under 3:00 the model gives NBA regular-season leaders 90.5% against 92.6% under the clock, and under 5:00 90.8% against 89.6%. The playoff rows rest on 313 games with a leader at the trigger, too few to read much into.

By margin (regular season and playoffs together), the model falls outside the real rate's 95% interval in 1 of 20 bins and outside the interval adjusted for 20 bins (Bonferroni) in 0. The widest such gap is NBA leads of 11-15: 99.7% under the clock (98.9% to 99.9%) against 98.4% in the model. Over all NBA leads of 9 or more, a summary chosen after seeing the bins, the model minus the real rate is -0.5 points (-0.8 to -0.2). By margin: `output/race_by_margin.csv`.

**Tier 3, the endgame audit.** What the clock does to real endings.

| League | Overtime | Free-throw share of points, last 4:00 + OT (last 4:00 of Q1-Q3; all of Q1-Q3) | Games with a foul logged as a take foul by the trailing team, last 2:00 | Real minutes for the last 2:00, close games (others) |
|---|---|---|---|---|
| NBA regular season | 4.7% | 23% (17%; 14%) | 26% | 10.2 (4.6) |
| NBA playoffs | 5.2% | 25% (20%; 16%) | 29% | 11.5 (5.3) |
| WNBA regular season | 2.9% | 28% (20%; 17%) | 25% | 11.3 (5.0) |
| WNBA playoffs | 11.6% | 28% (20%; 17%) | 29% | 11.3 (5.9) |

Close games are within 5 points at 2:00 of Q4; minutes are medians of liveData wall-clock stamps. The last 4:00 of Q1 to Q3 is the fairer baseline for free throws, since the team-foul bonus is usually on there too and Elam keeps it: in the NBA regular season the endgame share is 5.4 points above it (4.9 to 5.9). The NBA regular-season close-game median is 10.2 minutes (9.9 to 10.4). "Take foul" is the play-by-play's own label, so the count is likely a floor for clock-stopping fouls. Elam would abolish overtime and the clock those fouls serve; this study does not estimate how long an Elam ending would take.
<!-- /gen:results -->

## Reproduce

```bash
python python/00_fetch_live.py      # liveData for playoff games (resumable)
python python/01_import.py          # events + checks against two other sources
python python/02_replay.py          # tier 1
python python/04_possessions.py     # points per possession
python python/05_race_model.py      # tier 2
python python/06_endgame_audit.py   # tier 3
python python/10_sensitivity.py     # tiers 1 and 2 under nearby rules
python python/11_intervals.py       # 95% intervals, resampling games
python python/14_final_point.py     # final point: NBA and WNBA races
python python/15_tbt_catalogue.py   # TBT's Elam Ending catalogue (PDF from TBT)
python python/12_fetch_tbt.py       # TBT 2024-26 play-by-play pages (slow, resumable)
python python/13_tbt_import.py      # TBT play-by-play: targets and final points
python python/16_tbt_final_point.py # final point: TBT's real Elam endings
python python/07_report.py          # this README's results
python python/08_story_figures.py   # page figures
bash run_checks.sh                  # every gate, including the R reconcile
```

The R pipeline is independent: `R/01_import.R` reads the same raw files
(play-by-play, liveData, game logs) and builds its own event and game
tables, and `R/04_possessions.R`, `R/02_replay.R`, `R/05_race_model.R`,
`R/06_endgame_audit.R`, `R/10_sensitivity.R`, `R/11_intervals.R`,
`R/14_final_point.R`, and `R/16_tbt_final_point.R` read only R-built tables.
`R/15_tbt_catalogue.R` reads TBT's catalogue PDF and `R/13_tbt_import.R`
the TBT play-by-play pages on their own. `python/03_reconcile.py` compares
the two event tables and 23 output tables: exact for text and counts, within 1e-9 for rates and
model probabilities. Bootstrap interval endpoints use random draws, which
cannot match across languages draw for draw, so they must agree within 10%
of the interval's width; point estimates and Wilson intervals still match
to 1e-9.

Raw play-by-play stays local (NBA.com terms), and so do TBT's catalogue
and play-by-play pages (used with TBT's written consent, December 8,
2026); `output/` holds game-level derived tables only.
