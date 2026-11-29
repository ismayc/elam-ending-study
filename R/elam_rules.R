# Shared R functions for the Elam rule: the literal replay (tier 1) and the
# race-to-target model (tier 2). Sourced by R/02_replay.R, R/05_race_model.R,
# and R/10_sensitivity.R. Written from docs/design.md and the model in
# python/05_race_model.py's docstring, not translated from the Python code.

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
  library(readr)
  library(tibble)
})

TRIGGER_SECS <- 240  # strictly under 4:00 of Q4
TARGET_MARGIN <- 8L  # TBT rule: leading score + 8

read_events_r <- function() {
  nanoparquet::read_parquet(file.path("data", "events_r.parquet")) |> arrange(gameId, seq)
}
read_games_r <- function() {
  read_csv(file.path("output", "games_r.csv"), progress = FALSE,
           col_types = cols(gameId = col_character(), home_team_id = col_character(),
                            away_team_id = col_character(), .default = col_guess()))
}

# Tier 1. The trigger is the first dead ball with strictly under
# trigger_secs left in Q4 (a game with none triggers at its last Q4 event);
# the target is the leading score then plus margin; from the trigger on, the
# first team to reach the target wins; if neither does before the real game
# ends, the game is unresolved.
replay_rule <- function(events, games, trigger_secs = TRIGGER_SECS, margin = TARGET_MARGIN) {
  q4 <- events |> filter(period == 4)
  dead <- q4 |>
    filter(dead_ball, secs_left < trigger_secs) |>
    slice_min(seq, n = 1, by = gameId) |>
    mutate(trigger_kind = "dead ball")
  fallback <- q4 |>
    filter(!gameId %in% dead$gameId) |>
    slice_max(seq, n = 1, by = gameId) |>
    mutate(trigger_kind = "end of regulation")
  trig <- bind_rows(dead, fallback) |>
    transmute(gameId, trigger_seq = seq, trigger_secs_left = secs_left,
              trigger_action = actionType, trigger_h = score_h, trigger_a = score_a,
              trigger_kind, target = pmax(score_h, score_a) + margin)

  reach <- events |>
    inner_join(trig |> select(gameId, trigger_seq, target), by = "gameId",
               relationship = "many-to-one") |>
    filter(seq > trigger_seq, score_h >= target | score_a >= target) |>
    slice_min(seq, n = 1, by = gameId) |>
    transmute(gameId, reach_seq = seq, reach_period = period, reach_secs_left = secs_left,
              elam_winner = if_else(score_h >= target, "home", "away"),
              reach_h = score_h, reach_a = score_a)

  games |>
    select(gameId, league, season, season_type, final_home, final_away, periods) |>
    left_join(trig, by = "gameId", relationship = "one-to-one") |>
    left_join(reach, by = "gameId", relationship = "one-to-one") |>
    mutate(
      actual_winner = if_else(final_home > final_away, "home", "away"),
      elam_winner = coalesce(elam_winner, "unresolved"),
      trigger_margin = abs(trigger_h - trigger_a),
      trigger_leader = case_when(trigger_h > trigger_a ~ "home",
                                 trigger_h < trigger_a ~ "away",
                                 .default = "tied"),
      overtime = periods > 4,
      flipped = elam_winner != "unresolved" & elam_winner != actual_winner
    ) |>
    arrange(gameId)
}

# Who has the ball after a start event: the side of the first shot,
# non-technical free throw, or turnover after it.
ball_after <- function(events, starts) {
  cand <- events |>
    filter(location %in% c("h", "v"),
           actionType %in% c("Made Shot", "Missed Shot", "Turnover") |
             (actionType == "Free Throw" & !grepl("technical", tolower(description)))) |>
    select(gameId, seq, location)
  starts |>
    inner_join(cand, by = "gameId", relationship = "many-to-many") |>
    filter(seq > start_seq) |>
    slice_min(seq, n = 1, by = c(gameId, start_seq)) |>
    transmute(gameId, start_seq, ball = location)
}

# Tier 2. P(home reaches its target first) from needs (nh, na). Possessions
# alternate and score k = 0..4 points with probabilities ph (home) and pa
# (away). With x = P(home wins | home ball) and y = P(home wins | away ball)
# at one state:  x = pH0 * y + C,  y = pA0 * x + B,  so
# x = (pH0 * B + C) / (1 - pH0 * pA0). States are solved in order of total
# need, so every smaller state exists first. Returns the (x, y) matrices.
race_table <- function(nh, na, ph, pa) {
  x <- matrix(NA_real_, nh, na)
  y <- matrix(NA_real_, nh, na)
  for (total in 2:(nh + na)) {
    for (h in max(1, total - na):min(nh, total - 1)) {
      a <- total - h
      cc <- sum(map_dbl(1:4, \(k) ph[k + 1] * (if (k >= h) 1 else y[h - k, a])))
      bb <- sum(map_dbl(1:4, \(k) pa[k + 1] * (if (k >= a) 0 else x[h, a - k])))
      x[h, a] <- (ph[1] * bb + cc) / (1 - ph[1] * pa[1])
      y[h, a] <- pa[1] * x[h, a] + bb
    }
  }
  list(x = x, y = y)
}

# A solver bound to one scoring-distribution table (ppp_distributions_r.csv).
# Tables are cached per distribution pair and grown when a larger need
# arrives, so each league-season is solved a handful of times, not per game.
make_solver <- function(dist) {
  probs <- function(d) unlist(d[paste0("p", 0:4)], use.names = FALSE)
  rows <- split(dist, seq_len(nrow(dist)))
  keyed <- function(scope) {
    sel <- keep(rows, \(r) r$scope == scope)
    set_names(map(sel, probs),
              map_chr(sel, \(r) paste(r$league, r$season, coalesce(r$team_id, ""), sep = "|")))
  }
  lg <- keyed("league"); off <- keyed("offense"); dfn <- keyed("defense")
  cache <- new.env()
  lookup <- function(cache_key, nh, na, home_ball, ph, pa) {
    tab <- cache[[cache_key]]
    if (is.null(tab) || nrow(tab$x) < nh || ncol(tab$x) < na) {
      size <- if (is.null(tab)) c(nh, na) else pmax(dim(tab$x), c(nh, na))
      tab <- race_table(size[1], size[2], ph, pa)
      cache[[cache_key]] <- tab
    }
    if (home_ball) tab$x[nh, na] else tab$y[nh, na]
  }
  # states: gameId, league, season, home_team_id, away_team_id, score_h,
  # score_a, ball. Adds target, p_home_league, and p_home_team (empty when
  # either team has no regular-season distribution).
  function(states, margin = TARGET_MARGIN, team = TRUE) {
    solved <- states |>
      mutate(target = pmax(score_h, score_a) + margin,
             nh = target - score_h, na = target - score_a,
             lkey = paste(league, season, "", sep = "|"),
             hkey = paste(league, season, home_team_id, sep = "|"),
             akey = paste(league, season, away_team_id, sep = "|"))
    solved$p_home_league <- pmap_dbl(
      list(solved$lkey, solved$nh, solved$na, solved$ball == "h"),
      \(k, nh, na, hb) lookup(paste("L", k), nh, na, hb, lg[[k]], lg[[k]]))
    solved$p_home_team <- if (!team) NA_real_ else pmap_dbl(
      list(solved$hkey, solved$akey, solved$nh, solved$na, solved$ball == "h"),
      \(hk, ak, nh, na, hb) {
        if (is.null(off[[hk]]) || is.null(off[[ak]])) return(NA_real_)
        lookup(paste("T", hk, ak), nh, na, hb,
               (off[[hk]] + dfn[[ak]]) / 2, (off[[ak]] + dfn[[hk]]) / 2)
      })
    solved |> select(-nh, -na, -lkey, -hkey, -akey)
  }
}

# Model columns for each game, from its trigger state.
game_races <- function(events, games, rep, solve, margin = TARGET_MARGIN, team = TRUE) {
  trig <- rep |> transmute(gameId, start_seq = trigger_seq, score_h = trigger_h,
                           score_a = trigger_a)
  trig |>
    left_join(ball_after(events, trig), by = c("gameId", "start_seq"),
              relationship = "one-to-one") |>
    inner_join(games |> select(gameId, league, season, season_type, home_team_id,
                               away_team_id), by = "gameId", relationship = "one-to-one") |>
    mutate(ball = coalesce(ball, "h")) |>
    solve(margin = margin, team = team) |>
    inner_join(rep |> select(gameId, actual_winner, trigger_margin, trigger_leader),
               by = "gameId", relationship = "one-to-one") |>
    mutate(p_actual_league = if_else(actual_winner == "home", p_home_league, 1 - p_home_league),
           p_actual_team = if_else(actual_winner == "home", p_home_team, 1 - p_home_team),
           p_leader_league = case_when(trigger_leader == "home" ~ p_home_league,
                                       trigger_leader == "away" ~ 1 - p_home_league,
                                       .default = NA_real_)) |>
    arrange(gameId)
}

# Rows per league, season, and season type, plus pooled seasons and all.
by_levels <- function(frame, summarise_fn) {
  bind_rows(summarise_fn(frame, league, season, season_type),
            summarise_fn(frame, league, season_type) |> mutate(season = "pooled"),
            summarise_fn(frame, league) |> mutate(season = "pooled", season_type = "all"))
}
