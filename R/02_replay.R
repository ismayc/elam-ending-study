# Tier 1, literal replay: the R implementation, written independently of
# python/02_replay.py from the rule in docs/design.md (R/elam_rules.R holds
# the rule). It reads R's own event and game tables (R/01_import.R), never a
# table Python built. python/03_reconcile.py compares the outputs cell by
# cell.
#
# Run from the repo root:  Rscript R/02_replay.R

source(file.path("R", "elam_rules.R"))

events <- read_events_r()
games <- read_games_r()
rep <- replay_rule(events, games)

summarize_by <- function(frame, ...) {
  frame |>
    group_by(...) |>
    # overtime_flipped and overtime_games come before flipped and overtime are
    # summed: summarise() masks a column with its own aggregate for every
    # later argument, and in the first draft overtime_flipped read the summed
    # flipped and equaled the overtime game count. 03_reconcile.py caught it.
    summarise(
      games = n(),
      trigger_dead_ball = sum(trigger_kind == "dead ball"),
      unresolved = sum(elam_winner == "unresolved"),
      overtime_resolved = sum(overtime & elam_winner != "unresolved"),
      overtime_flipped = sum(overtime & flipped),
      flipped = sum(flipped),
      overtime_games = sum(overtime),
      leader_wins_actual = sum(trigger_leader == actual_winner),
      leader_wins_elam = sum(trigger_leader == elam_winner),
      tied_at_trigger = sum(trigger_leader == "tied"),
      reached_in_ot = sum(!is.na(reach_period) & reach_period > 4),
      .groups = "drop"
    ) |>
    mutate(flip_rate = flipped / games, unresolved_rate = unresolved / games,
           decided = games - unresolved, flip_rate_decided = flipped / decided)
}
summ <- by_levels(rep, summarize_by) |> arrange(league, season, season_type)

labels <- c("0", "1", "2", "3", "4", "5", "6", "7-8", "9-10", "11-15", "16+")
marg <- rep |>
  mutate(margin = as.character(cut(trigger_margin, c(-Inf, 0, 1, 2, 3, 4, 5, 6, 8, 10, 15, Inf),
                                   labels = labels))) |>
  summarise(unresolved = sum(elam_winner == "unresolved"), games = n(),
            flipped = sum(flipped), .by = c(league, margin)) |>
  mutate(flip_rate = flipped / games, unresolved_rate = unresolved / games)

write_csv(marg, file.path("output", "replay_by_margin_r.csv"), na = "")
write_csv(rep |> select(gameId, trigger_seq, trigger_secs_left, trigger_kind, trigger_h,
                        trigger_a, target, reach_seq, reach_period, reach_secs_left,
                        reach_h, reach_a, elam_winner, actual_winner, trigger_margin,
                        trigger_leader, overtime, flipped),
          file.path("output", "replay_games_r.csv"), na = "")
write_csv(summ, file.path("output", "replay_summary_r.csv"), na = "")
cat("wrote output/replay_games_r.csv, replay_summary_r.csv, and replay_by_margin_r.csv\n")
