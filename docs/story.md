# What if the NBA and WNBA used the Elam Ending?

The Elam Ending turns the game clock off near the end and plays to a target
score instead. The Basketball Tournament (TBT) version used here switches on
at the first dead ball with under four minutes left in the fourth quarter,
and the first team to reach the leading score plus 8 wins. This study asks
what that rule would have done to the last three seasons of both leagues:
4,866 games, every regular-season and playoff game of NBA 2023-24 to 2025-26
and WNBA 2024 to 2026. The short answer: under the TBT settings it would
barely move the odds of the team ahead, and it would turn off the clock
that drives today's endings, in which the last two minutes of a close NBA
game take a median of 10.2 real minutes. How long an Elam ending itself
would take is not measured here. How many winners it would change, this data
cannot pin down: a literal replay of the real play-by-play changes 3.0% of
NBA regular-season games, and treating the Elam ending as independent of
the real one changes 14.5%. In the replay, the changes fall on games that
were close at the trigger. And the winning point would seldom be a free
throw: 16.7% of the 360 real Elam endings The Basketball Tournament has
played since 2020, under its current foul rule, ended on one, close to the
18.0% of NBA and WNBA races to a target inside games.

<div class="tiles">
<div class="tile"><div class="label">Winners changed, literal replay</div>
<div class="value">3.0%</div>
<div class="sub">NBA regular-season games whose real play-by-play, read under the rule, crowns the other team (111 of 3,690; 95% interval 2.5% to 3.6%). The replay cannot decide 38% of games; among the rest, 4.8% change winner.</div></div>
<div class="tile"><div class="label">Leader's odds</div>
<div class="value">90.7 vs 90.6</div>
<div class="sub">Percent of NBA regular-season games won by the team ahead at the trigger: real games against the race model. Difference -0.16 points (from the unrounded rates), 95% interval -1.0 to +0.7.</div></div>
<div class="tile"><div class="label">Model check</div>
<div class="value">9,092</div>
<div class="sub">Real races to leader + 8 inside games; the model is within about 1.3 points of the observed rate in every bin, though above it in 6 of 6.</div></div>
<div class="tile"><div class="label">Close-game endings</div>
<div class="value">10.2 min</div>
<div class="sub">Median real minutes for the last 2:00 of an NBA regular-season game within 5 points (95% interval 9.9 to 10.4), against 4.6 otherwise.</div></div>
</div>

<div class="eyebrow beat">The question</div>

## Three ways to answer something unobservable

Nobody knows exactly how these games would have gone without a clock,
because teams play the end of a game to the clock: they foul to stop it,
hold for the last shot, and call timeouts to set up a play. So the question
gets three answers, each with an honest claim attached.

The first is a literal replay. Each game's real play-by-play is read from
the trigger on, and the first team whose real score reaches the target wins.
That keeps every clock-driven decision the teams actually made, so it is one
reading of the rule, not a forecast, and not a bound on the true answer
either.

The second is a model of the race to the target. From the score and
possession at the trigger, it computes the exact chance that each team gets
there first, using how often possessions score 0, 1, 2, 3, or 4 points when
nobody is playing to the clock. Before it is used on endings, it is checked
against real races to "leader + 8" that happen inside games, in the second
and third quarters.

The third is an audit of the endings the rule would remove: overtime, fouls
to stop the clock, the free-throw share of late points, and how long the
last two minutes really take.

{{svg:dg2_three_answers|How the NBA regular season's games flow through the three answers; each band's width is a count of games. The literal replay decides most games and leaves the rest open. Every game, decided or open, flows on to the race model, which was checked first on real races inside games. The audit sits alongside and measures what the clock adds after the trigger.}}

Every result was computed twice, in Python and in R, each starting from the
raw play-by-play files, and the two agree on every cell; interval endpoints
that come from random resampling agree within a tenth of the interval's
width. Final scores were checked against the league's game logs (all 4,866
match) and late-game scores against a second play-by-play feed. Intervals
resample whole games.

<div class="eyebrow beat">Literal replay</div>

## A few close games change hands in the replay

The replay stops each game the moment a team reaches the target, so a
real comeback after that moment no longer counts. The game with the latest
such finish shows how that changes a winner: the Lakers reached the target
first, and the Bulls won the real game at the buzzer.

{{svg:dg1_one_game|One real game read under the rule. At the trigger the Lakers led, which set the target. They reached it first, so the Elam game ends there with the Lakers winning; the seconds the Bulls used to win the real game are never played. The game is picked by rule: among NBA regular-season flips decided in regulation with no overtime, the one whose target was reached latest.}}

Under a literal replay, 3.0% of NBA regular-season games (95% interval 2.5%
to 3.6%) and 3.0% of WNBA regular-season games crown the other team. Most of
them were close at the trigger: 16% of NBA games tied at the trigger
(regular season and playoffs together) change winner, and no game with a
lead of more than 15 does.

{{fig:fig1_replay_margin_py|Share of games whose winner changes under a literal replay, by the margin at the trigger, regular season and playoffs together. Close games change hands most often; no NBA or WNBA game led by more than 15 does. The margin bins are not equal in width.}}

The replay cannot decide every game. In 38% of NBA regular-season games
neither team reaches the target before the real final buzzer. Those games
are mostly lopsided: 57% of NBA games (regular season and playoffs) led by
16 or more at the trigger end that way, against 13% of one-point games.
Among the games the replay does decide, 4.8% of NBA regular-season games
change winner (95% interval 4.0% to 5.8%).

How many winners Elam would really change is not identified by this data.
The data show how often the team ahead wins under each rule, not how the two
results of one game pair up. If the Elam ending were independent of how the
real game went after the trigger, the race model below says 14.5% of NBA
regular-season games would change winner (95% interval 13.8% to 15.2%); if
the Elam result followed the real one whenever it could, almost none would.
The literal replay is one pairing inside that range. Its rate also moves
with the rule: with the trigger under 3:00 it changes 1.7% of NBA
regular-season games and under 5:00 4.5%, mostly because the real clock
leaves more or fewer games time to finish (66% and 19% undecided). Among
decided games it stays between 4.7% and 5.6% across the trigger and target
settings tried.

<div class="eyebrow beat">Race to the target</div>

## The team ahead keeps about the same odds

The race model reads the same game from its trigger state instead of from
what happened next. It made the Lakers clear favorites to reach the target
first, and in the replay they did.

{{svg:dg3_race_step|One step of the race model, on the same game. Each possession scores 0 to 4 points with the shares shown, measured on possessions where nobody plays to the clock. From the trigger, the Bulls' possession leads to one of five states; repeating that step from every state until one team reaches the target gives the exact chance each team gets there first.}}

On the 9,092 real mid-game races, the model said the favorite would get
there first 86.8% of the time; it did 86.2% of the time. The largest miss
for any range of predictions was about 1.3 points, and its Brier score was 0.098,
against 0.119 for always guessing the overall rate. But the model leans
toward the favorite: its prediction sits above the observed rate in 6 of 6
bins (a sign test gives p = 0.03), even though the overall gap of 0.6
points has a 95% interval of -0.1 to +1.2. The races come from the same
games whose possessions set the scoring rates, so this check is in-sample.

{{fig:fig3_calibration_py|Predicted against observed on 9,092 real races to leader + 8 in the second and third quarters. Points on the dashed line would be perfect; every bin is within about 1.3 points of it, and every bin sits slightly on the favorite's side.}}

Applied to the endings, it says the rule would barely change how often the
team ahead at the trigger wins: 90.7% of NBA regular-season games under the
clock, 90.6% under Elam, a difference of -0.16 points with a 95% interval of
-1.0 to +0.7. In the WNBA it is 90.0% against 89.3%, a difference of -0.8
points (-2.6 to +1.1). Neither difference is distinguishable from zero in
this data. Since endgame leaders sit in the model's top bins, where it runs
slightly high, the real Elam rate for leaders may be a little lower than the
model says.

The near tie also depends on the TBT settings. With the trigger under 3:00
the model gives NBA regular-season leaders 90.5% against 92.6% under the
clock; under 5:00, 90.8% against 89.6%. So the result is that the TBT
pairing of 4:00 and plus 8 happens to match the clock's late-game edge for
the leader, not that any Elam rule would.

At big leads the model sits below the real rate. NBA teams up 11 to 15
(regular season and playoffs) won 99.7% of real games, with a 95% interval
of 98.9% to 99.9%, and the model gives them 98.4%. That is the only one of
the 20 margin bins whose interval excludes the model, about what chance
alone would give across 20 bins, and the interval adjusted for 20 bins
(98.1% to 99.95%) contains it. Across all NBA leads of 9 or more, the model
is 0.5 points below the real rate (95% interval -0.8 to -0.2), a summary
chosen after seeing the bins. With no clock to run out, a trailing team
always gets one more chance, which would explain it, but this data does not
show that.

{{fig:fig2_leader_margin_py|How often the team ahead at the trigger wins, by margin, regular season and playoffs together. Dots are real games with 95% intervals; lines are the race model's Elam forecast. The model falls outside the interval in one of the 20 bins, NBA leads of 11 to 15, about what chance alone would give across 20 bins. The margin bins are not equal in width.}}

The playoffs show bigger gaps, but they rest on 313 games with a leader at
the trigger, too few to read much into.

<div class="eyebrow beat">The endings it would remove</div>

## The clock-driven endings

The clock shapes the end of a real game in ways the rule would remove.

| | Overtime | Free-throw share of points, last 4:00 and overtime (last 4:00 of Q1-Q3) | Trailing team commits a foul logged as a take foul, last 2:00 | Real minutes for the last 2:00, close games (others) |
|---|---|---|---|---|
| NBA regular season | 4.7% | 23% (17%) | 26% of games | 10.2 (4.6) |
| WNBA regular season | 2.9% | 28% (20%) | 25% of games | 11.3 (5.0) |

Free throws make up 23% of NBA regular-season points in the last four
minutes and overtime, against 14% in the first three quarters as a whole
and 17% in the last four minutes of those quarters, when the team-foul
bonus is usually on, as it would be under Elam. So 5.4 points of the share
(95% interval 4.9 to 5.9) are not explained by the bonus. A trailing team
commits a foul logged as a take foul, the play-by-play's label for a
deliberate foul, in the last two minutes of 26% of NBA regular-season games
(95% interval 24.7% to 27.5%). That is likely a floor for clock-stopping
fouls: some late fouls by a trailing team are logged as plain personal
fouls, and whether those were deliberate is unverified here. And the last
two minutes of a close NBA regular-season game take a median of 10.2 real
minutes (95% interval 9.9 to 10.4), more than twice the 4.6 of other games;
NBA games separated by more than 20 at 2:00 take 3.5. This study does not
estimate how long an Elam ending itself would take: shooting fouls, bonus
free throws, timeouts, and reviews would remain.

{{fig:fig4_minutes_margin_py|Median real minutes for the last two minutes of the fourth quarter, by the margin with 2:00 left, regular season and playoffs together. The dashed lines are each league's neutral two minutes (the third quarter from 6:00 to 4:00); the solid line is two minutes of game time.}}

<div class="eyebrow beat">The final point</div>

## How often does a free throw end it?

Under the rule a game ends on the point that reaches the target, so a
natural question is what kind of point that is. The guess going in was at
least 25% free throws: late fouls, bonus free throws, and a team that
needs just one point.

Real Elam endings answer it. The Basketball Tournament (TBT), which has
played the Elam Ending since 2017, keeps a catalogue of every one: the
date, the final score, the player who hit the final shot, and the type of
shot. TBT shared it for this study. TBT also told this study, on December
27, 2026, that from 2020 a foul on the floor in the bonus during the Elam
Ending gives one free throw and the ball, a change that should leave fewer
games ending at the line, so the data should only go back to 2020. Across
the 360 TBT games from 2020 to 2026, the winning point was a free throw in
60, or 16.7% (95% interval 13.2% to 20.9%). Two-point baskets ended 184
games and threes 116.

Under the earlier rule, 2017 to 2019, the share was 22.8% (33 of 145; 16.7%
to 30.2%). The later share is 6.1 points lower, the direction TBT expected,
but the 95% interval for the difference runs from 14.3 points lower to 1.3
points higher, so this data cannot tell the two periods apart. The earlier
years may also differ in the target: TBT's target was the leading score
plus 8 by 2020, as reported by ESPN on March 4, 2020, and secondary sources
say it was plus 7 in 2017 and 2018. That is unverified here, and those two
years hold 82 of the 145 earlier games.

TBT's play-by-play for 2024 to 2026 checks the catalogue. In all 142 games
where the play-by-play shows a clear target, it names the same kind of
final shot as the catalogue. Those games give 15.5% (22 of 142; 10.5% to
22.3%).

{{svg:dg4_every_finish|Every race to the target as 100 squares, colored by the kind of point that ended it. The dashed outline holds the first 25 squares, the guess going in. TBT's real Elam endings from 2020 to 2026 end on a free throw 17 times in 100, close to the 18 in 100 of NBA and WNBA races to leader + 8 inside games, played with no clock to stop. In the literal replay, games whose target is reached before the final minute do about the same; games reached in the final minute, when trailing teams foul to stop the clock, end on one nearly half the time.}}

The share holds from year to year within each rule. It runs from 11.1% in
2021 to 27.0% in 2019, and every year's interval holds its own period's
share, so the differences between years are about what chance alone would
give.

{{fig:fig7_tbt_by_year_py|Free-throw share of the final point in TBT's Elam endings by year, with 95% intervals, against each rule period's share (dotted for 2017 to 2019, dashed for 2020 to 2026, when TBT's current bonus-foul rule began) and the 25% guess (grey dashed line). 2017 is TBT's Jamboree, 11 games, and 2020 has 22 games, so their intervals are the widest.}}

The NBA and WNBA proxies land in the same place. The 9,092 mid-game races
that checked the race model are races to leader + 8 that nobody plays to
the clock. In them the final point is a free throw 18.0% of the time
(1,637 races; 95% interval 17.2% to 18.8%): 17.7% in the NBA and 19.2% in
the WNBA. The literal replay's 3,005 decided games give 34.6% (32.9% to
36.3%), but that number is mostly the clock talking.

Split the replay by when the target was reached and the free-throw share
sits near the mid-game level until the last minute: 21.2% with a minute or
more left (19.0% to 23.5%). In the final minute it jumps to 46.8% (44.4% to
49.3%), and in the last 30 seconds to 61.3%. Those are the minutes when a
trailing team fouls on purpose to stop the clock, the behavior the rule
exists to remove. Replay games that reach the target in overtime end on a
free throw 15.9% of the time, though only 138 do.

{{fig:fig6_ft_by_clock_py|Free-throw share of the final point in the literal replay, by the time left in the fourth quarter when the target is reached. Shaded bands are 95% intervals; dashed lines are each league's mid-game races and the 25% guess. Overtime stands apart, with its own interval. The NBA share is flat until the final minute and then climbs, as clock-stopping fouls take over; the WNBA share starts to rise a little earlier, inside wide intervals.}}

What the winner still needs before its final trip to score shapes the
answer. A team that needs one point can end the game on a single free
throw. In TBT's play-by-play, 11 of the 57 winners that needed one point
finished at the line (19.3%), against 9 of 55 that needed two (16.4%) and
2 of 30 that needed three or more (6.7%), who need an and-one or a fouled
three. The mid-game races show the same order on far more races: 21.7%,
15.4%, and 14.2%.

{{svg:dg5_need_flow|The NBA and WNBA mid-game races traced from the points the winner still needed before its final trip to how it finished. Bands are counts of races. Teams needing one point end on a free throw most often, but even there field goals end most races.}}

So the guess is too high. TBT's real endings since 2020 sit below 25%,
interval included, and so do both leagues' mid-game races and the NBA
replay before the final minute. Two estimates reach the guess. The WNBA
replay with a minute or more left gives 30.5%, though the interval, 24.8%
to 36.8%, rests on 220 games. TBT's 2017 to 2019 interval, on 145 games,
reaches 30.2%. A worry going in was that a real ending, with the team-foul
bonus on more often than in a mid-game race, might end at the line more
often. TBT's games since 2020 cannot test that worry on their own, since
TBT's bonus-foul rule is meant to make free-throw finishes rarer. Under the
earlier rule the share was higher, but not by enough to tell apart from
chance.

{{fig:fig5_prior_check_py|Free-throw share of the final point by source, with 95% intervals, against the 25% guess (dashed). The top rows are TBT's real Elam endings: the catalogue's 2020 to 2026 games (TBT's current bonus-foul rule), its 2017 to 2019 games (the earlier rule), and the 2024 to 2026 games checked against play-by-play (pbp). Replay early means the target was reached with 1:00 or more left in the fourth quarter; late means the final minute. TBT since 2020, both mid-game estimates, and the NBA early replay sit below the guess; TBT 2017 to 2019 and the WNBA early replay straddle it; the late replay, driven by clock-stopping fouls, sits far above it.}}

TBT is not the NBA or WNBA: it is a summer tournament with its own
rosters, and teams with a season to play may close games differently. Its
rules differ too: from 2020, a team fouled in the bonus during the Elam
Ending gets one free throw and keeps the ball, not two free throws, a change
ESPN reported on March 4, 2020 as aimed at fewer game-ending free throws.
TBT confirmed the rule to this study on December 27, 2026, which is why the
main TBT figure here starts in 2020.
The NBA and WNBA races here were played under each league's own foul
rules. The catalogue's shot types for 2017 to 2023 are TBT's own record; only 2024 to
2026 could be checked against play-by-play. Two 2024 play-by-play logs do
not show a target that fits the final score, so those games keep the
catalogue's finish and add nothing to the play-by-play counts, and five
2026 games in the catalogue have no play-by-play page. The Canadian Elite
Basketball League, which also plays to a target, is not included.

<div class="eyebrow beat">Limits</div>

## What this does not show

The literal replay keeps the clock strategy the real teams used, and the
race model assumes possessions score the way they do when nobody watches
the clock. Real Elam endings would sit somewhere else: teams would stop
fouling and holding, and might shoot differently with a target in sight.
The model also treats each possession as independent and gives each team its
league's or its own season's scoring rates, with no adjustment for who is on
the floor. Its intervals hold the model's probabilities fixed, so they leave
out the uncertainty in the scoring rates themselves, and its calibration is
in-sample. The NBA's real target-score games are All-Star exhibitions, too
few and too unlike competitive play to test it on. The 2026 WNBA Finals
were still being played when the data was first pulled; they were added once
the series ended.
