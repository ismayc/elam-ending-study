# Sensitivity: tiers 1 and 2 under nearby versions of the Elam rule, the R
# implementation of python/10_sensitivity.py (target plus 7 and plus 9;
# trigger under 3:00 and under 5:00). Reads R's own tables only.
# python/03_reconcile.py compares output/sensitivity_r.csv with the Python
# table cell by cell.
#
# Run from the repo root:  Rscript R/10_sensitivity.R

source(file.path("R", "elam_rules.R"))

SPECS <- tribble(~trigger_secs, ~margin,
                 240, 8L,
                 240, 7L,
                 240, 9L,
                 180, 8L,
                 300, 8L)

events <- read_events_r()
games <- read_games_r()
dist <- read_csv(file.path("output", "ppp_distributions_r.csv"), progress = FALSE,
                 col_types = cols(team_id = col_character(), .default = col_guess()))
solve <- make_solver(dist)

one_rule <- function(trigger_secs, margin) {
  rep <- replay_rule(events, games, trigger_secs, margin)
  game_races(events, games, rep, solve, margin = margin, team = FALSE) |>
    inner_join(rep |> select(gameId, elam_winner, flipped), by = "gameId",
               relationship = "one-to-one") |>
    summarise(games = n(),
              unresolved = sum(elam_winner == "unresolved"),
              flipped = sum(flipped),
              led_games = sum(trigger_leader != "tied"),
              leader_won_clock = sum(trigger_leader != "tied" & trigger_leader == actual_winner),
              leader_wins_elam_league = sum(p_leader_league, na.rm = TRUE),
              expected_flips_league = sum(1 - p_actual_league),
              .by = c(league, season_type)) |>
    mutate(trigger_secs = trigger_secs, margin = margin,
           decided = games - unresolved,
           flip_rate = flipped / games,
           flip_rate_decided = flipped / decided,
           unresolved_rate = unresolved / games,
           leader_win_rate_clock = leader_won_clock / led_games,
           leader_win_rate_elam_league = leader_wins_elam_league / led_games,
           expected_flip_rate_league = expected_flips_league / games,
           elam_minus_clock = leader_win_rate_elam_league - leader_win_rate_clock)
}

out <- pmap(SPECS, one_rule) |>
  list_rbind() |>
  select(trigger_secs, margin, league, season_type, games, unresolved, decided, flipped,
         flip_rate, flip_rate_decided, unresolved_rate, led_games, leader_win_rate_clock,
         leader_win_rate_elam_league, elam_minus_clock, expected_flip_rate_league) |>
  arrange(trigger_secs, margin, league, season_type)
write_csv(out, file.path("output", "sensitivity_r.csv"), na = "")
cat("wrote output/sensitivity_r.csv\n")
