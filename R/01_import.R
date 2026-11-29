# Events and games from the raw inputs: the R implementation, written from
# the rules in python/01_import.py's docstrings and docs/design.md. It reads
# the same raw files Python reads, never a table Python built:
#   - regular season: playbyplay-study's PlayByPlayV3 cache, one parquet per
#     game (../playbyplay-study/data/raw_pbp/);
#   - playoffs: the nbastatsv3_po_* archives in data/raw/, and liveData for
#     the 2026 WNBA playoffs (data/raw/live/);
#   - checks: LeagueGameLog (../playoff-series-study/data/raw/gamelogs/) and
#     the liveData feed for every V3 game's endgame.
# Writes data/events_r.parquet (local) and output/games_r.csv.
# python/03_reconcile.py compares both with the Python build, row by row.
#
# Run from the repo root:  Rscript R/01_import.R

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
  library(readr)
  library(stringr)
  library(tibble)
})

PBP_DIR <- file.path("..", "playbyplay-study", "data", "raw_pbp")
LIVE_DIR <- file.path("..", "playbyplay-study", "data", "pbpstats_live", "pbp")
GAMELOG_DIR <- file.path("..", "playoff-series-study", "data", "raw", "gamelogs")
RAW_DIR <- file.path("data", "raw")
LIVE_PLAYOFF_DIR <- file.path(RAW_DIR, "live")

EXPECTED <- c("00223" = 1230, "00224" = 1230, "00225" = 1230,
              "10224" = 240, "10225" = 286, "10226" = 330,
              "00423" = 82, "00424" = 84, "00425" = 85,
              "10424" = 22, "10425" = 24, "10426" = 23)
LIVE_ONLY <- "10426"
PLAYOFF_ARCHIVES <- c("nbastatsv3_po_2023", "nbastatsv3_po_2024", "nbastatsv3_po_2025",
                      "wnba_nbastatsv3_po_2024", "wnba_nbastatsv3_po_2025")
KEEP <- c("gameId", "actionNumber", "clock", "period", "teamId", "location",
          "actionType", "subType", "description", "shotResult", "isFieldGoal",
          "scoreHome", "scoreAway")
V3_DEAD <- c("Foul", "Timeout", "Violation", "Jump Ball", "Substitution",
             "Instant Replay", "Ejection")
LIVE_DEAD <- c("foul", "timeout", "violation", "jumpball", "substitution",
               "instantreplay", "ejection", "stoppage")

# League, season label, and season type from the 10-character game ID.
add_game_meta <- function(df) {
  yy <- as.integer(substr(df$gameId, 4, 5))
  df |>
    mutate(league = if_else(substr(gameId, 1, 2) == "00", "nba", "wnba"),
           season = if_else(league == "nba",
                            sprintf("20%02d-%02d", yy, yy + 1L),
                            sprintf("20%02d", yy)),
           season_type = if_else(substr(gameId, 3, 3) == "4", "playoffs", "regular"))
}

# Every column of the V3 sources is text; an empty cell stays "".
read_regular <- function() {
  files <- list.files(PBP_DIR, pattern = "\\.parquet$", full.names = TRUE)
  files <- files[substr(basename(files), 1, 5) %in% names(EXPECTED)]
  map(files, \(f) nanoparquet::read_parquet(f)[KEEP]) |> list_rbind()
}

read_playoffs <- function() {
  map(PLAYOFF_ARCHIVES, \(name) {
    con <- archive::archive_read(file.path(RAW_DIR, paste0(name, ".tar.xz")),
                                 paste0(name, ".csv"))
    read_csv(con, col_types = cols(.default = col_character()), na = character(),
             trim_ws = FALSE, progress = FALSE) |>
      mutate(gameId = str_pad(gameId, 10, pad = "0")) |>
      select(all_of(KEEP))
  }) |> list_rbind()
}

# Typed events in game-clock order with running scores (design.md, "Data
# checks"): only a scoring row sets a score, and only its own team's; the
# running score is the running maximum; order is period, then clock
# (descending), then actionNumber.
prepare <- function(df) {
  df |>
    mutate(actionType = str_trim(actionType), subType = str_trim(subType),
           scoring = actionType %in% c("Made Shot", "Free Throw"),
           score_h = if_else(scoring & location == "h", scoreHome, ""),
           score_a = if_else(scoring & location == "v", scoreAway, ""),
           score_h = suppressWarnings(as.integer(na_if(score_h, ""))),
           score_a = suppressWarnings(as.integer(na_if(score_a, ""))),
           period = as.integer(period),
           actionNumber = as.numeric(actionNumber),
           secs_left = as.numeric(str_match(clock, "PT(\\d+)M")[, 2]) * 60 +
             as.numeric(str_match(clock, "M([\\d.]+)S")[, 2])) |>
    filter(!is.na(secs_left)) |>
    arrange(gameId, period, desc(secs_left), actionNumber) |>
    group_by(gameId) |>
    mutate(score_h = cummax(coalesce(score_h, 0L)),
           score_a = cummax(coalesce(score_a, 0L)),
           seq = row_number() - 1L) |>
    ungroup() |>
    mutate(dead_ball = actionType %in% V3_DEAD |
             (actionType == "Turnover" & !subType %in% c("Bad Pass", "Lost Ball")),
           feed = "V3") |>
    select(-scoring, -scoreHome, -scoreAway, -clock) |>
    add_game_meta()
}

clock_secs <- function(clock) {
  as.numeric(str_match(clock, "^PT(\\d+)M")[, 2]) * 60 +
    as.numeric(str_match(clock, "M([0-9.]+)S$")[, 2])
}

live_actions <- function(path) jsonlite::fromJSON(path, simplifyVector = TRUE)$game$actions

# A column that a liveData file may lack, as a vector of the right length.
col_or <- function(a, name, default) {
  if (name %in% names(a)) a[[name]] else rep(default, nrow(a))
}

# liveData games with no V3 source: the score is stamped on every action and
# actions are in game order, so no reordering or stamp rules apply.
read_live_only <- function() {
  files <- list.files(LIVE_PLAYOFF_DIR, pattern = "\\.json$", full.names = TRUE)
  files <- files[substr(basename(files), 1, 5) %in% LIVE_ONLY]
  map(files, \(path) {
    a <- live_actions(path)
    kind <- a$actionType
    made <- coalesce(col_or(a, "shotResult", NA_character_) == "Made", FALSE)
    sub <- coalesce(col_or(a, "subType", NA_character_), "")
    descriptor <- coalesce(col_or(a, "descriptor", NA_character_), "")
    team <- col_or(a, "teamId", NA)
    g <- tibble(
      gameId = str_remove(basename(path), "\\.json$"),
      actionNumber = as.numeric(a$actionNumber),
      period = as.integer(a$period),
      secs_left = clock_secs(a$clock),
      teamId = if_else(is.na(team) | team == 0, "", as.character(team)),
      actionType = case_when(kind %in% c("2pt", "3pt") & made ~ "Made Shot",
                             kind %in% c("2pt", "3pt") ~ "Missed Shot",
                             kind == "freethrow" ~ "Free Throw",
                             .default = kind),
      subType = if_else(kind == "foul" & descriptor == "take", "Personal Take", sub),
      description = coalesce(col_or(a, "description", NA_character_), ""),
      shotResult = coalesce(col_or(a, "shotResult", NA_character_), ""),
      isFieldGoal = as.character(coalesce(col_or(a, "isFieldGoal", 0L), 0L)),
      score_h = as.integer(a$scoreHome),
      score_a = as.integer(a$scoreAway),
      dead_ball = kind %in% LIVE_DEAD |
        (kind == "turnover" & !sub %in% c("bad pass", "lost ball"))
    )
    # Home team: the team whose scoring actions raise scoreHome.
    raised <- g$teamId[which(diff(g$score_h) > 0) + 1]
    home <- names(which.max(table(raised)))
    g |>
      mutate(location = case_when(teamId == "" ~ "",
                                  teamId == home ~ "h",
                                  .default = "v"),
             score_h = cummax(score_h), score_a = cummax(score_a),
             seq = row_number() - 1L, feed = "liveData")
  }) |>
    list_rbind() |>
    add_game_meta()
}

# Home and away team IDs from the events' location flags.
home_away <- function(events) {
  events |>
    filter(location %in% c("h", "v"), !teamId %in% c("0", "")) |>
    count(gameId, location, teamId) |>
    slice_max(n, n = 1, with_ties = FALSE, by = c(gameId, location)) |>
    select(-n) |>
    tidyr::pivot_wider(names_from = location, values_from = teamId) |>
    rename(home_team_id = h, away_team_id = v)
}

# LeagueGameLog team points, one row per team-game, matched by team ID.
official_finals <- function() {
  names <- c("nba_2024", "nba_2025", "nba_2026", "wnba_2024", "wnba_2025", "wnba_2026")
  files <- file.path(GAMELOG_DIR, paste0(rep(names, each = 2), "_", c("rs", "po"), ".csv"))
  files[file.exists(files)] |>
    map(\(f) read_csv(f, col_types = cols(.default = col_character()), progress = FALSE) |>
          select(GAME_ID, TEAM_ID, PTS)) |>
    list_rbind() |>
    transmute(gameId = str_pad(GAME_ID, 10, pad = "0"), team_id = TEAM_ID,
              pts = as.integer(as.numeric(PTS))) |>
    filter(substr(gameId, 1, 5) %in% names(EXPECTED))
}

# From the liveData feed: each game's final score, and the score at the end
# of every clock instant from 5:00 of Q4 on (overtime included).
live_scores <- function(game_ids) {
  per_game <- map(game_ids, \(g) {
    path <- if (substr(g, 3, 3) == "2") file.path(LIVE_DIR, paste0("live_", g, ".json")) else
      file.path(LIVE_PLAYOFF_DIR, paste0(g, ".json"))
    if (!file.exists(path)) {
      return(list(final = tibble(gameId = g, live_home = NA_integer_, live_away = NA_integer_),
                  instants = NULL))
    }
    a <- live_actions(path)
    n <- nrow(a)
    inst <- tibble(gameId = g, period = as.integer(a$period), secs_left = clock_secs(a$clock),
                   live_h = as.integer(a$scoreHome), live_a = as.integer(a$scoreAway)) |>
      filter(period > 4 | (period == 4 & secs_left <= 300)) |>
      # The last action of each instant, in the feed's own order.
      summarise(across(c(live_h, live_a), last), .by = c(gameId, period, secs_left))
    list(final = tibble(gameId = g, live_home = as.integer(a$scoreHome[n]),
                        live_away = as.integer(a$scoreAway[n])),
         instants = inst)
  })
  list(finals = map(per_game, "final") |> list_rbind(),
       instants = map(per_game, "instants") |> list_rbind())
}

problems <- character()

events <- bind_rows(read_regular(), read_playoffs()) |> prepare()
live_only <- read_live_only()
events <- bind_rows(events, live_only |> select(all_of(names(events))))

counts <- events |> distinct(gameId) |> count(prefix = substr(gameId, 1, 5))
for (p in names(EXPECTED)) {
  got <- counts$n[counts$prefix == p]
  if (!length(got) || got != EXPECTED[[p]]) {
    problems <- c(problems, sprintf("game count %s: expected %d, got %s", p,
                                    EXPECTED[[p]], if (length(got)) got else "none"))
  }
}

finals <- events |>
  summarise(league = first(league), season = first(season),
            season_type = first(season_type),
            final_home = last(score_h), final_away = last(score_a),
            periods = max(period), .by = gameId) |>
  left_join(home_away(events), by = "gameId", relationship = "one-to-one")

log <- official_finals()
games <- finals |>
  left_join(log |> rename(home_team_id = team_id, off_home = pts),
            by = c("gameId", "home_team_id"), relationship = "one-to-one") |>
  left_join(log |> rename(away_team_id = team_id, off_away = pts),
            by = c("gameId", "away_team_id"), relationship = "one-to-one") |>
  mutate(final_ok = coalesce(final_home == off_home & final_away == off_away, FALSE))
bad <- games |> filter(!final_ok)
problems <- c(problems, sprintf("final mismatch %s: pbp %d-%d, LeagueGameLog %s-%s",
                                bad$gameId, bad$final_home, bad$final_away,
                                bad$off_home, bad$off_away)[seq_len(nrow(bad))])

# Endgame cross-feed check, every V3 game, by clock instant.
v3_ids <- games |> filter(!substr(gameId, 1, 5) %in% LIVE_ONLY) |> pull(gameId)
live <- live_scores(v3_ids)
v3_instants <- events |>
  filter(gameId %in% v3_ids, period > 4 | (period == 4 & secs_left <= 300)) |>
  summarise(score_h = last(score_h), score_a = last(score_a),
            .by = c(gameId, period, secs_left))
endgame <- v3_instants |>
  inner_join(live$instants, by = c("gameId", "period", "secs_left"),
             relationship = "one-to-one")
differ <- endgame |>
  summarise(live_instants = n(),
            live_instants_differ = sum(score_h != live_h | score_a != live_a),
            .by = gameId)
cat(sprintf("endgame cross-feed: %s shared instants in %s of %s V3 games; %d differ in %d games\n",
            format(nrow(endgame), big.mark = ","), format(n_distinct(endgame$gameId), big.mark = ","),
            format(length(v3_ids), big.mark = ","), sum(differ$live_instants_differ),
            sum(differ$live_instants_differ > 0)))
if (n_distinct(endgame$gameId) < 0.99 * length(v3_ids)) {
  problems <- c(problems, "endgame cross-feed covers under 99% of V3 games")
}

games <- games |>
  left_join(live$finals, by = "gameId", relationship = "one-to-one") |>
  left_join(differ, by = "gameId", relationship = "one-to-one") |>
  mutate(live_instants = coalesce(live_instants, 0L),
         live_instants_differ = coalesce(live_instants_differ, 0L),
         live_final_ok = live_home == off_home & live_away == off_away,
         endgame_check = case_when(
           substr(gameId, 1, 5) %in% LIVE_ONLY ~ "liveData only",
           live_instants == 0 ~ "no shared instants",
           live_instants_differ == 0 ~ "agrees",
           final_ok & !coalesce(live_final_ok, FALSE) ~ "liveData wrong",
           .default = "UNRESOLVED")) |>
  select(-live_home, -live_away, -live_final_ok) |>
  arrange(gameId)
unresolved <- games |> filter(endgame_check == "UNRESOLVED") |> pull(gameId)
problems <- c(problems, sprintf("endgame score differs from liveData in %s, and LeagueGameLog does not settle it",
                                unresolved)[seq_along(unresolved)])

cat(sprintf("events: %s rows, %s games\n", format(nrow(events), big.mark = ","),
            format(n_distinct(events$gameId), big.mark = ",")))
for (p in problems) cat("PROBLEM", p, "\n")

nanoparquet::write_parquet(events |> arrange(gameId, seq), file.path("data", "events_r.parquet"))
write_csv(games, file.path("output", "games_r.csv"), na = "")
cat(sprintf("01_import (R): %s (%s games, %d problems); wrote data/events_r.parquet and output/games_r.csv\n",
            if (length(problems)) "FAILED" else "PASSED",
            format(nrow(games), big.mark = ","), length(problems)))
if (length(problems)) quit(status = 1)
