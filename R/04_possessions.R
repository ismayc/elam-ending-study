# Points per possession, the input to the tier 2 race model: the R
# implementation, written from the rules in python/04_possessions.py's
# docstring. It reads playbyplay-study's pbpstats possession builds (the same
# raw input Python reads) and this study's R event table
# (data/events_r.parquet, from R/01_import.R), never a table Python built.
# Writes output/ppp_distributions_r.csv; python/03_reconcile.py compares it
# with output/ppp_distributions.csv cell by cell.
#
# Run from the repo root:  Rscript R/04_possessions.R

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
  library(readr)
})

POSS_DIR <- file.path("..", "playbyplay-study", "data", "possessions")
MAX_K <- 4L  # 4 or more points in one possession pooled

events <- nanoparquet::read_parquet(file.path("data", "events_r.parquet")) |>
  select(gameId, seq, period, secs_left, score_h, score_a) |>
  arrange(gameId, seq)
games <- read_csv(file.path("output", "games_r.csv"), progress = FALSE,
                  col_types = cols(gameId = col_character(), home_team_id = col_character(),
                                   away_team_id = col_character(), .default = col_guess()))

# Possessions with a field-goal attempt, turnover, or free-throw attempt.
# IDs are stored as numbers; written out as whole-number text to match
# games_r.csv.
poss <- list.files(POSS_DIR, pattern = "\\.parquet$", full.names = TRUE) |>
  map(\(f) nanoparquet::read_parquet(f)[c("game_id", "PERIOD", "start_secs", "end_secs",
                                          "offense_team_id", "FGA", "TURNOVERS", "FTA")]) |>
  list_rbind() |>
  filter(FGA + TURNOVERS + FTA > 0) |>
  transmute(gameId = sprintf("%010.0f", game_id), period = as.integer(PERIOD),
            start_secs, end_secs, offense_team_id = sprintf("%.0f", offense_team_id)) |>
  mutate(poss_id = row_number())

teams <- games |> select(gameId, home_team_id, away_team_id, league, season)
poss <- poss |>
  inner_join(teams, by = "gameId", relationship = "many-to-one") |>
  mutate(off_side = if_else(offense_team_id == home_team_id, "h", "v"),
         defense_team_id = if_else(offense_team_id == home_team_id, away_team_id, home_team_id))

# One row per scoring change: the side that scored and how many points.
scores <- events |>
  mutate(dh = score_h - lag(score_h, default = 0L),
         da = score_a - lag(score_a, default = 0L), .by = gameId) |>
  filter(dh > 0 | da > 0) |>
  mutate(side = if_else(dh > 0, "h", "v"), pts = pmax(dh, da), t = floor(secs_left))

# Each scoring change goes to one possession of the scoring team whose
# window holds its floored clock (end <= t <= start); when two qualify, the
# one with t strictly under its start, then the earlier-ending one.
owned_points <- poss |>
  select(poss_id, gameId, period, start_secs, end_secs, off_side) |>
  inner_join(scores |> select(gameId, period, seq, t, side, pts),
             by = join_by(gameId, period, off_side == side, start_secs >= t, end_secs <= t)) |>
  mutate(strict = t < start_secs) |>
  arrange(gameId, seq, desc(strict), start_secs) |>
  distinct(gameId, seq, .keep_all = TRUE) |>
  summarise(points = sum(pts), .by = poss_id)

# Clock-neutral: Q1 to Q3 possessions starting with more than 60 seconds
# left, Q4 possessions starting with more than 5:00 left, and never a
# period's first possession (its listed offense is unreliable).
poss <- poss |>
  left_join(owned_points, by = "poss_id", relationship = "one-to-one") |>
  mutate(points = coalesce(points, 0L),
         period_start = start_secs == max(start_secs), .by = c(gameId, period)) |>
  mutate(neutral = ((period <= 3 & start_secs > 60) | (period == 4 & start_secs > 300)) &
           !period_start)

# Coverage: points owned by possessions against points scored, after each
# period's first possession.
first_poss <- poss |> filter(period_start) |> select(gameId, period, ps_end = end_secs)
owned <- poss |>
  left_join(first_poss, by = c("gameId", "period"), relationship = "many-to-many") |>
  filter(start_secs <= ps_end) |>
  summarise(owned_pts = sum(points), possessions = n(), .by = c(league, season))
scored <- scores |>
  inner_join(teams |> select(gameId, league, season), by = "gameId",
             relationship = "many-to-one") |>
  inner_join(first_poss, by = c("gameId", "period"), relationship = "many-to-many") |>
  filter(t < ps_end) |>
  summarise(all_pts = sum(pts), .by = c(league, season))
coverage <- owned |> inner_join(scored, by = c("league", "season")) |>
  mutate(share = owned_pts / all_pts) |>
  arrange(league, season)
print(coverage)
low <- coverage |> filter(share < 0.99)
problems <- sprintf("possession points cover %.4f of points in %s %s",
                    low$share, low$league, low$season)[seq_len(nrow(low))]

neutral <- poss |> filter(neutral) |> mutate(k = pmin(points, MAX_K))
distribution <- function(scope, team_col = NULL) {
  neutral |>
    mutate(team_id = if (is.null(team_col)) NA_character_ else .data[[team_col]]) |>
    summarise(n = n(), mean_points = mean(points),
              p0 = mean(k == 0), p1 = mean(k == 1), p2 = mean(k == 2),
              p3 = mean(k == 3), p4 = mean(k == 4),
              .by = c(league, season, team_id)) |>
    mutate(scope = scope, .before = 1)
}
dist <- bind_rows(distribution("league"),
                  distribution("offense", "offense_team_id"),
                  distribution("defense", "defense_team_id")) |>
  select(scope, league, season, team_id, n, mean_points, p0:p4) |>
  arrange(scope, league, season, team_id)

for (p in problems) cat("PROBLEM", p, "\n")
write_csv(dist, file.path("output", "ppp_distributions_r.csv"), na = "")
cat(sprintf("04_possessions (R): %s (%s possessions, %d problems); wrote output/ppp_distributions_r.csv\n",
            if (length(problems)) "FAILED" else "PASSED", format(nrow(poss), big.mark = ","),
            length(problems)))
if (length(problems)) quit(status = 1)
