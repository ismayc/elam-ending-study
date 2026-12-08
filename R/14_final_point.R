# How often is the winning point of an Elam ending a free throw? The R
# implementation, written from the definitions in docs/design.md (December
# 8, 2026) and python/14_final_point.py's docstring. It reads R's own tables
# (events_r.parquet, games_r.csv, replay_games_r.csv,
# race_calibration_games_r.csv), never a table Python built.
# python/03_reconcile.py compares the outputs cell by cell.
#
# Run from the repo root:  Rscript R/14_final_point.R

source(file.path("R", "elam_rules.R"))

CALIB_SECS <- 360
CLOCK_BIN_SECS <- 30
CLOCK_BIN_LAST <- 4
Z <- 1.96
KEYS <- c("source", "gameId", "race_period")

events <- read_events_r()
games <- read_games_r()
replay <- read_csv(file.path("output", "replay_games_r.csv"), progress = FALSE,
                   col_types = cols(gameId = col_character(), .default = col_guess()))
calib <- read_csv(file.path("output", "race_calibration_games_r.csv"), progress = FALSE,
                  col_types = cols(gameId = col_character(), .default = col_guess()))
info <- games |> select(gameId, league, season, season_type)

# The replay's decided games, started at the trigger.
replay_races <- replay |>
  filter(elam_winner != "unresolved") |>
  transmute(source = "replay", gameId, race_period = 4L, start_seq = trigger_seq, target) |>
  inner_join(info, by = "gameId", relationship = "one-to-one")

# The calibration races: first dead ball under 6:00 of Q2 and of Q3 in each
# regular-season game, kept to the races R/05_race_model.R scored.
regular <- info |> filter(season_type == "regular")
mid_races <- events |>
  filter(gameId %in% regular$gameId, period %in% c(2L, 3L), dead_ball,
         secs_left < CALIB_SECS) |>
  slice_min(seq, n = 1, by = c(gameId, period)) |>
  transmute(gameId, race_period = as.integer(period), start_seq = seq,
            target = pmax(score_h, score_a) + TARGET_MARGIN) |>
  inner_join(calib |> transmute(gameId, race_period = as.integer(race_period)),
             by = c("gameId", "race_period"), relationship = "one-to-one") |>
  inner_join(regular, by = "gameId", relationship = "many-to-one") |>
  mutate(source = "mid_game")

races <- bind_rows(
  replay_races |> mutate(start_seq = as.numeric(start_seq), target = as.numeric(target)),
  mid_races |> mutate(start_seq = as.numeric(start_seq), target = as.numeric(target)))

win <- events |>
  select(gameId, seq, period, secs_left, location, actionType, description, score_h, score_a) |>
  inner_join(races |> select(all_of(KEYS), start_seq, target), by = "gameId",
             relationship = "many-to-many") |>
  filter(seq >= start_seq)

reach <- win |>
  filter(seq > start_seq, score_h >= target | score_a >= target) |>
  slice_min(seq, n = 1, by = all_of(KEYS)) |>
  transmute(source, gameId, race_period, reach_seq = seq, reach_period = period,
            reach_secs_left = secs_left, reach_action = actionType,
            winner = if_else(score_h >= target, "home", "away"))

joined <- win |>
  inner_join(reach, by = KEYS, relationship = "many-to-one") |>
  mutate(same_instant = period == reach_period & secs_left == reach_secs_left,
         win_score = if_else(winner == "home", score_h, score_a))

whistle <- joined |>
  filter(seq < reach_seq, !same_instant) |>
  slice_max(seq, n = 1, by = all_of(KEYS)) |>
  select(all_of(KEYS), whistle_score = win_score)

shot <- joined |>
  filter(same_instant, location == if_else(winner == "home", "h", "v"),
         actionType == "Made Shot") |>
  slice_min(seq, n = 1, by = all_of(KEYS)) |>
  transmute(source, gameId, race_period,
            shot_value = if_else(grepl("3PT", description, fixed = TRUE), 3, 2))

fp <- races |>
  left_join(reach, by = KEYS, relationship = "one-to-one") |>
  left_join(whistle, by = KEYS, relationship = "one-to-one") |>
  left_join(shot, by = KEYS, relationship = "one-to-one") |>
  mutate(
    need_raw = target - whistle_score,
    basket = !is.na(shot_value) & shot_value >= need_raw,
    finish = case_when(is.na(need_raw) ~ NA_character_,
                       basket & shot_value == 3 ~ "three",
                       basket ~ "two",
                       TRUE ~ "ft"),
    overshoot = if_else(basket, shot_value - need_raw, 0),
    need = if_else(need_raw >= 3, "3+", as.character(need_raw)),
    window = case_when(source == "mid_game" ~ "mid_game",
                       reach_period > 4 ~ "overtime",
                       reach_secs_left < 60 ~ "q4_last_minute",
                       TRUE ~ "q4_before_last_minute"),
    clock_bin = case_when(
      source != "replay" ~ NA_character_,
      reach_period > 4 ~ "ot",
      TRUE ~ as.character(as.integer(pmin(floor(reach_secs_left / CLOCK_BIN_SECS),
                                          CLOCK_BIN_LAST))))
  ) |>
  select(source, gameId, race_period, league, season, season_type, start_seq, target,
         reach_seq, reach_period, reach_secs_left, winner, reach_action, need_raw,
         shot_value, finish, need, overshoot, window, clock_bin) |>
  arrange(source, gameId, race_period)

stopifnot(nrow(fp) == nrow(races), !anyNA(fp$finish), all(fp$need_raw >= 1),
          all(between(fp$overshoot, 0, 2)))

wilson <- function(k, n) {
  p <- k / n
  centre <- (p + Z^2 / (2 * n)) / (1 + Z^2 / n)
  half <- Z * sqrt(p * (1 - p) / n + Z^2 / (4 * n^2)) / (1 + Z^2 / n)
  list(lo = centre - half, hi = centre + half)
}

count_finish <- function(frame, keys) {
  frame |>
    summarise(races = n(), ft = sum(finish == "ft"), two = sum(finish == "two"),
              three = sum(finish == "three"), .by = all_of(keys)) |>
    mutate(ft_share = ft / races,
           ft_lo = wilson(ft, races)$lo, ft_hi = wilson(ft, races)$hi)
}

summ_keys <- c("source", "league", "season_type", "window")
summ <- list()
for (lg in c(FALSE, TRUE)) for (st in c(FALSE, TRUE)) for (wd in c(FALSE, TRUE)) {
  x <- fp
  if (lg) x$league <- "both"
  if (st) x$season_type <- "all"
  if (wd) x$window <- "all"
  summ[[length(summ) + 1]] <- count_finish(x, summ_keys)
}
summ <- bind_rows(summ) |>
  distinct(across(all_of(summ_keys)), .keep_all = TRUE) |>
  filter(!(source == "mid_game" & window == "mid_game")) |>
  arrange(across(all_of(summ_keys)))

need_keys <- c("source", "league", "need", "finish")
need <- bind_rows(fp, fp |> mutate(league = "both")) |>
  summarise(races = n(), .by = all_of(need_keys)) |>
  arrange(across(all_of(need_keys)))

rep_fp <- fp |> filter(source == "replay")
clock <- bind_rows(rep_fp, rep_fp |> mutate(league = "both")) |>
  count_finish(c("league", "clock_bin")) |>
  select(-two, -three) |>
  arrange(league, clock_bin)

write_csv(fp, file.path("output", "final_point_games_r.csv"), na = "")
write_csv(summ, file.path("output", "final_point_summary_r.csv"), na = "")
write_csv(need, file.path("output", "final_point_need_r.csv"), na = "")
write_csv(clock, file.path("output", "final_point_by_clock_r.csv"), na = "")
cat("wrote output/final_point_games_r.csv, final_point_summary_r.csv,",
    "final_point_need_r.csv, and final_point_by_clock_r.csv\n")
