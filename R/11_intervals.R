# Intervals for every headline number: the R implementation of
# python/11_intervals.py (see its docstring for the methods). Games are the
# resampling unit. Rates of games use a 95% Wilson interval; the rest use a
# percentile bootstrap over games with B = 4,000 draws. It reads R's own
# tables only. python/03_reconcile.py matches point estimates and Wilson
# endpoints exactly and bootstrap endpoints within 10% of the interval's
# width, since random draws cannot match across languages.
#
# Run from the repo root:  Rscript R/11_intervals.R

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
  library(readr)
  library(tibble)
})

B <- 4000
Z <- 1.96
BIG_LEAD <- 9
set.seed(20261128)

read_out <- function(name) {
  read_csv(file.path("output", name), progress = FALSE,
           col_types = cols(gameId = col_character(), .default = col_guess()))
}
rep <- read_out("replay_games_r.csv")
games <- read_csv(file.path("output", "games_r.csv"), progress = FALSE,
                  col_types = cols(gameId = col_character(), .default = col_guess())) |>
  select(gameId, league, season_type)
race <- read_out("race_games_r.csv") |>
  inner_join(rep |> select(gameId, actual_winner, trigger_leader, trigger_margin),
             by = "gameId", relationship = "one-to-one") |>
  inner_join(games, by = "gameId", relationship = "one-to-one")
rep <- rep |> inner_join(games, by = "gameId", relationship = "one-to-one")
end <- read_out("endgame_games_r.csv") |>
  inner_join(games, by = "gameId", relationship = "one-to-one")
cal <- read_csv(file.path("output", "race_calibration_r.csv"), progress = FALSE,
                show_col_types = FALSE) |>
  filter(version == "league")
cal_games <- read_out("race_calibration_games_r.csv")

wilson <- function(k, n, z = Z) {
  p <- k / n
  centre <- (p + z^2 / (2 * n)) / (1 + z^2 / n)
  half <- z * sqrt(p * (1 - p) / n + z^2 / (4 * n^2)) / (1 + z^2 / n)
  c(centre - half, centre + half)
}

# Percentile 95% interval of stat(idx) over B resamples of n games.
boot <- function(n, stat) {
  vals <- map_dbl(seq_len(B), \(b) stat(sample.int(n, n, replace = TRUE)))
  unname(quantile(vals, c(0.025, 0.975), type = 7))
}

ci_row <- function(metric, league, season_type, estimate, ci, n, method) {
  tibble(metric, league, season_type, estimate, lo = ci[1], hi = ci[2], n, method)
}

one_group <- function(lg, st) {
  r <- rep |> filter(league == lg, season_type == st)
  n <- nrow(r)
  unres <- sum(r$elam_winner == "unresolved")
  flips <- sum(r$flipped)
  g <- race |> filter(league == lg, season_type == st, trigger_leader != "tied") |>
    arrange(gameId)
  won <- as.numeric(g$trigger_leader == g$actual_winner)
  pm <- g$p_leader_league
  d <- pm - won
  ef <- race |> filter(league == lg, season_type == st) |> arrange(gameId) |>
    mutate(ef = 1 - p_actual_league) |> pull(ef)
  e <- end |> filter(league == lg, season_type == st) |> arrange(gameId)
  share <- function(num, den) \(i) sum(e[[num]][i]) / sum(e[[den]][i])
  ft <- list(endgame_ft_share = share("endgame_ft_pts", "endgame_pts"),
             q1_q3_ft_share = share("q1_q3_ft_pts", "q1_q3_pts"),
             q1_q3_last4_ft_share = share("q1_q3_last4_ft_pts", "q1_q3_last4_pts"))
  gap <- \(i) ft$endgame_ft_share(i) - ft$q1_q3_last4_ft_share(i)
  ok <- !is.na(e$real_secs_q4_last2)
  close <- e$real_secs_q4_last2[ok & e$margin_at_2min <= 5] / 60
  other <- e$real_secs_q4_last2[ok & e$margin_at_2min > 5] / 60
  ne <- nrow(e)
  # Draw order matches python/11_intervals.py, metric by metric.
  bind_rows(
    ci_row("flip_rate", lg, st, flips / n, wilson(flips, n), n, "wilson"),
    ci_row("flip_rate_decided", lg, st, flips / (n - unres), wilson(flips, n - unres),
           n - unres, "wilson"),
    ci_row("unresolved_rate", lg, st, unres / n, wilson(unres, n), n, "wilson"),
    ci_row("leader_clock", lg, st, mean(won), wilson(sum(won), length(won)), length(won),
           "wilson"),
    ci_row("leader_elam_model", lg, st, mean(pm), boot(length(pm), \(i) mean(pm[i])),
           length(pm), "bootstrap"),
    ci_row("leader_elam_minus_clock", lg, st, mean(d), boot(length(d), \(i) mean(d[i])),
           length(d), "bootstrap"),
    ci_row("expected_flip_rate", lg, st, mean(ef), boot(length(ef), \(i) mean(ef[i])),
           length(ef), "bootstrap"),
    ci_row("overtime_rate", lg, st, mean(e$overtime), wilson(sum(e$overtime), ne), ne, "wilson"),
    ci_row("trailing_take_rate", lg, st, mean(e$take_fouls_trailing_last2 > 0),
           wilson(sum(e$take_fouls_trailing_last2 > 0), ne), ne, "wilson"),
    imap(ft, \(f, metric) ci_row(metric, lg, st, f(seq_len(ne)), boot(ne, f), ne,
                                 "bootstrap")) |> list_rbind(),
    ci_row("endgame_minus_last4_ft_share", lg, st, gap(seq_len(ne)), boot(ne, gap), ne,
           "bootstrap"),
    ci_row("median_min_close", lg, st, median(close),
           boot(length(close), \(i) median(close[i])), length(close), "bootstrap"),
    ci_row("median_min_not_close", lg, st, median(other),
           boot(length(other), \(i) median(other[i])), length(other), "bootstrap")
  )
}

big_lead <- function(lg) {
  g <- race |> filter(league == lg, trigger_leader != "tied", trigger_margin >= BIG_LEAD) |>
    arrange(gameId)
  d <- g$p_leader_league - as.numeric(g$trigger_leader == g$actual_winner)
  ci_row("big_lead_elam_minus_clock", lg, "all", mean(d), boot(length(d), \(i) mean(d[i])),
         length(d), "bootstrap")
}

# Calibration: games are resampled with both of their races.
cg <- cal_games |>
  arrange(gameId, race_period) |>
  mutate(fav = if_else(p_home_league >= 0.5, p_home_league, 1 - p_home_league),
         first = if_else(p_home_league >= 0.5, home_first, 1L - home_first))
per_game <- cg |> summarise(fav = sum(fav), first = sum(first), races = n(), .by = gameId)
cal_gap <- \(i) (sum(per_game$fav[i]) - sum(per_game$first[i])) / sum(per_game$races[i])
bins <- cal |> filter(!bin %in% c("all", "brier"))
over <- sum(bins$mean_predicted > bins$observed)
m <- nrow(bins)
sign_p <- min(1, 2 * sum(choose(m, max(over, m - over):m)) / 2^m)

out <- bind_rows(
  map(c("nba", "wnba"), \(lg) bind_rows(one_group(lg, "regular"), one_group(lg, "playoffs"),
                                        big_lead(lg))) |> list_rbind(),
  ci_row("calibration_gap", "all", "regular", mean(cg$fav) - mean(cg$first),
         boot(nrow(per_game), cal_gap), nrow(per_game), "bootstrap"),
  ci_row("calibration_bins_over", "all", "regular", over, c(NA, NA), m, "count"),
  ci_row("calibration_sign_test_p", "all", "regular", sign_p, c(NA, NA), m, "exact")
)
write_csv(out, file.path("output", "intervals_r.csv"), na = "")
cat(sprintf("wrote output/intervals_r.csv (%d intervals)\n", nrow(out)))
