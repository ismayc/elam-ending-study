# Tier 2, race to target: the R implementation, written from the model in
# python/05_race_model.py's docstring (the solver is in R/elam_rules.R). It
# reads R's own tables: data/events_r.parquet and output/games_r.csv
# (R/01_import.R), output/replay_games_r.csv (R/02_replay.R), and
# output/ppp_distributions_r.csv (R/04_possessions.R). python/03_reconcile.py
# compares the outputs cell by cell.
#
# Run from the repo root:  Rscript R/05_race_model.R

source(file.path("R", "elam_rules.R"))

CALIB_SECS <- 360
N_BINS_TESTED <- 20  # leader-rate bins compared with the model, both leagues

events <- read_events_r()
games <- read_games_r()
replay <- read_csv(file.path("output", "replay_games_r.csv"), progress = FALSE,
                   col_types = cols(gameId = col_character(), .default = col_guess()))
dist <- read_csv(file.path("output", "ppp_distributions_r.csv"), progress = FALSE,
                 col_types = cols(team_id = col_character(), .default = col_guess()))
solve <- make_solver(dist)

rg <- game_races(events, games, replay, solve)

summ_by <- function(frame, ...) {
  frame |>
    group_by(...) |>
    summarise(games = n(),
              expected_flips_league = sum(1 - p_actual_league),
              expected_flips_team = sum(1 - p_actual_team),
              led_games = sum(trigger_leader != "tied"),
              leader_won_clock = sum(trigger_leader != "tied" & trigger_leader == actual_winner),
              leader_wins_elam_league = sum(p_leader_league, na.rm = TRUE),
              .groups = "drop") |>
    mutate(expected_flip_rate_league = expected_flips_league / games,
           expected_flip_rate_team = expected_flips_team / games,
           leader_win_rate_clock = leader_won_clock / led_games,
           leader_win_rate_elam_league = leader_wins_elam_league / led_games)
}
summ <- by_levels(rg, summ_by)

# Leader's win rate by margin at the trigger: real games with a 95% Wilson
# interval, and a Bonferroni-adjusted one for the 20 bins compared.
wilson <- function(p, n, z) {
  centre <- (p + z^2 / (2 * n)) / (1 + z^2 / n)
  half <- z * sqrt(p * (1 - p) / n + z^2 / (4 * n^2)) / (1 + z^2 / n)
  list(lo = centre - half, hi = centre + half)
}
z <- 1.96
z_adj <- qnorm(1 - 0.05 / (2 * N_BINS_TESTED))
labels <- c("1", "2", "3", "4", "5", "6", "7-8", "9-10", "11-15", "16+")
marg <- rg |>
  filter(trigger_leader != "tied") |>
  mutate(margin = as.character(cut(trigger_margin, c(-Inf, 1, 2, 3, 4, 5, 6, 8, 10, 15, Inf),
                                   labels = labels)),
         won = as.numeric(trigger_leader == actual_winner),
         p_leader_team = if_else(trigger_leader == "home", p_home_team, 1 - p_home_team)) |>
  summarise(games = n(), clock = mean(won), elam_league = mean(p_leader_league),
            elam_team = mean(p_leader_team), .by = c(league, margin)) |>
  mutate(clock_lo = wilson(clock, games, z)$lo, clock_hi = wilson(clock, games, z)$hi,
         elam_minus_clock = elam_league - clock,
         clock_lo_adj = wilson(clock, games, z_adj)$lo,
         clock_hi_adj = wilson(clock, games, z_adj)$hi)

# Calibration races: the first dead ball under 6:00 of Q2 and of Q3 in every
# regular-season game; outcome = who first reaches leader + 8.
reg <- games |> filter(season_type == "regular") |>
  select(gameId, league, season, home_team_id, away_team_id)
ev <- events |> filter(gameId %in% reg$gameId)
start <- ev |>
  filter(period %in% c(2L, 3L), dead_ball, secs_left < CALIB_SECS) |>
  slice_min(seq, n = 1, by = c(gameId, period)) |>
  transmute(gameId, race_period = period, start_seq = seq, score_h, score_a)
csolved <- start |>
  left_join(ball_after(ev, start |> select(gameId, start_seq)),
            by = c("gameId", "start_seq"), relationship = "one-to-one") |>
  inner_join(reg, by = "gameId", relationship = "many-to-one") |>
  filter(!is.na(ball)) |>
  solve()
outcome <- ev |>
  inner_join(csolved |> select(gameId, race_period, start_seq, target), by = "gameId",
             relationship = "many-to-many") |>
  filter(seq > start_seq, score_h >= target | score_a >= target) |>
  slice_min(seq, n = 1, by = c(gameId, race_period)) |>
  transmute(gameId, race_period, home_first = as.integer(score_h >= target))
cr <- csolved |> inner_join(outcome, by = c("gameId", "race_period"),
                            relationship = "one-to-one")

calibration <- function(version) {
  d <- cr |>
    mutate(p = .data[[paste0("p_home_", version)]]) |>
    filter(!is.na(p)) |>
    mutate(p_fav = if_else(p >= 0.5, p, 1 - p),
           fav_first = if_else(p >= 0.5, home_first, 1L - home_first),
           bin = as.character(cut(p_fav, c(0.5, 0.6, 0.7, 0.8, 0.9, 0.95, Inf), right = FALSE,
                                  labels = c("[0.5, 0.6)", "[0.6, 0.7)", "[0.7, 0.8)",
                                             "[0.8, 0.9)", "[0.9, 0.95)", "[0.95, inf)"))))
  base <- mean(d$fav_first)
  bind_rows(
    d |> summarise(races = n(), mean_predicted = mean(p_fav), observed = mean(fav_first),
                   .by = bin),
    tibble(bin = "all", races = nrow(d), mean_predicted = mean(d$p_fav), observed = base),
    tibble(bin = "brier", races = nrow(d), mean_predicted = mean((d$p_fav - d$fav_first)^2),
           observed = mean((base - d$fav_first)^2))
  ) |>
    mutate(version = version)
}
cal <- map(c("league", "team"), calibration) |> list_rbind()

write_csv(rg |> select(gameId, ball, target, p_home_league, p_home_team, p_actual_league,
                       p_leader_league), file.path("output", "race_games_r.csv"), na = "")
write_csv(summ, file.path("output", "race_summary_r.csv"), na = "")
write_csv(marg, file.path("output", "race_by_margin_r.csv"), na = "")
write_csv(cal, file.path("output", "race_calibration_r.csv"), na = "")
# The calibration races, for R/11_intervals.R's game-level bootstrap.
write_csv(cr |> select(gameId, race_period, p_home_league, home_first) |> arrange(gameId, race_period),
          file.path("output", "race_calibration_games_r.csv"), na = "")
cat("wrote output/race_*_r.csv\n")
