# Read TBT's 2024 to 2026 play-by-play: the R implementation, written from
# the rules in docs/design.md (December 9, 2026) and python/13_tbt_import.py's
# docstring. It parses the raw HTML itself with xml2 and joins to R's own
# catalogue (output/tbt_catalogue_r.csv), never a table Python built.
# python/03_reconcile.py compares output/tbt_games_r.csv with tbt_games.csv.
#
# Run from the repo root:  Rscript R/13_tbt_import.R

source(file.path("R", "elam_rules.R"))
suppressPackageStartupMessages(library(xml2))

ELAM_MARGIN <- 8L
DEAD_BALL <- "foul by|timeout|deadball rebound|turnover|enters the game|goes to the bench|jump ball|violation"
MONTHS <- "(January|February|March|April|May|June|July|August|September|October|November|December)"

squish <- function(x) trimws(gsub("[[:space:] ]+", " ", x))

parse_page <- function(path) {
  doc <- read_html(path, encoding = "UTF-8")
  heads <- squish(xml_text(xml_find_all(doc, "//h1")))
  title_re <- paste0("^(.*?) (?:at|vs\\.) (.*) (", MONTHS, " [0-9]{1,2}, [0-9]{4})$")
  title <- heads[grepl(title_re, heads, perl = TRUE)][1]
  if (is.na(title)) stop("no 'team at/vs. team date' heading: ", path, call. = FALSE)
  m <- regmatches(title, regexec(title_re, title, perl = TRUE))[[1]]
  periods <- list()
  for (tbl in xml_find_all(doc, "//table[caption]")) {
    label <- squish(xml_text(xml_find_first(tbl, "./caption")))
    rows <- list()
    for (tr in xml_find_all(tbl, ".//tr")) {
      cells <- squish(xml_text(xml_find_all(tr, "./td|./th")))
      if (length(cells) != 4 || !grepl("^[0-9]+ ?- ?[0-9]+$", cells[3])) next
      sc <- as.integer(strsplit(gsub(" ", "", cells[3]), "-")[[1]])
      side <- if (nzchar(cells[2])) "visitor" else if (nzchar(cells[4])) "home" else ""
      rows[[length(rows) + 1]] <- list(clock = cells[1], side = side,
                                       play = if (nzchar(cells[2])) cells[2] else cells[4],
                                       v = sc[1], h = sc[2])
    }
    if (length(rows)) periods[[length(periods) + 1]] <- list(label = label, rows = rows)
  }
  page_text <- squish(xml_text(doc))
  hdr <- regmatches(page_text, regexec("Target Score:\\s*([0-9]+)", page_text))[[1]]
  list(visitor = m[2], home = m[3],
       date = format(as.Date(m[4], format = "%B %d, %Y"), "%Y-%m-%d"),
       periods = periods, header_target = if (length(hdr)) as.integer(hdr[2]) else NA_integer_)
}

# A turnover followed by a steal is a live ball, not a dead ball.
dead_ball <- function(rows, i) {
  p <- rows[[i]]$play
  if (!grepl(DEAD_BALL, p, ignore.case = TRUE)) return(FALSE)
  if (grepl("turnover", p, ignore.case = TRUE) && i < length(rows)) {
    return(!startsWith(tolower(rows[[i + 1]]$play), "steal"))
  }
  TRUE
}

secs <- function(clock) {
  p <- strsplit(clock, ":")[[1]]
  as.integer(p[1]) * 60L + as.integer(floor(as.numeric(p[2])))
}

elam_segment <- function(periods) {
  labels <- vapply(periods, `[[`, "", "label")
  q4 <- match("4th Quarter", labels)
  if (is.na(q4)) stop("no 4th quarter table", call. = FALSE)
  rows_of <- function(idx) unlist(lapply(periods[idx], `[[`, "rows"), recursive = FALSE)
  if (length(periods) > q4) {
    return(list(layout = "period_table", before = rows_of(seq_len(q4)),
                elam = rows_of((q4 + 1):length(periods))))
  }
  q4_rows <- periods[[q4]]$rows
  layout <- "in_q4"
  k <- which(vapply(seq_along(q4_rows), function(i) secs(q4_rows[[i]]$clock) <= 240 &&
                      dead_ball(q4_rows, i), TRUE))[1]
  if (is.na(k)) {
    # Clock never logs under 4:00: the first dead ball on the final, frozen clock.
    last <- q4_rows[[length(q4_rows)]]$clock
    k <- which(vapply(seq_along(q4_rows), function(i) q4_rows[[i]]$clock == last &&
                        dead_ball(q4_rows, i), TRUE))[1]
    layout <- "in_q4_frozen"
  }
  if (is.na(k)) stop("no dead ball at or under 4:00 of the 4th quarter", call. = FALSE)
  before <- c(if (q4 > 1) rows_of(seq_len(q4 - 1)) else list(), q4_rows[seq_len(k)])
  elam <- if (k < length(q4_rows)) q4_rows[(k + 1):length(q4_rows)] else list()
  list(layout = layout, before = before, elam = elam)
}

made <- function(play) grepl(" made ", paste0(" ", tolower(play), " "), fixed = TRUE)

final_point <- function(rows, target, winner) {
  w <- if (winner == "visitor") "v" else "h"
  cross <- which(vapply(rows, function(r) r[[w]] >= target, TRUE))[1]
  r <- rows[[cross]]
  play <- tolower(r$play)
  if (r$side != winner || !made(play)) stop("crossing row is not the winner's made shot", call. = FALSE)
  finish <- if (grepl("free throw", play, fixed = TRUE)) "ft" else if (grepl("3-pt", play, fixed = TRUE)) "three" else "two"
  start <- cross
  fg_seen <- finish != "ft"
  i <- cross - 1L
  while (i >= 1) {
    ri <- rows[[i]]
    p <- tolower(ri$play)
    scored <- if (i > 1) !(ri$v == rows[[i - 1]]$v && ri$h == rows[[i - 1]]$h) else TRUE
    if (ri$side == winner && made(p) && grepl("free throw", p, fixed = TRUE) && !fg_seen) {
      start <- i
    } else if (ri$side == winner && made(p) && !grepl("free throw", p, fixed = TRUE) && !fg_seen) {
      start <- i
      fg_seen <- TRUE
    } else if (scored || grepl("missed|turnover|rebound", p)) {
      break
    }
    i <- i - 1L
  }
  after <- unique(vapply(rows[cross:length(rows)], function(x) x[[w]], 1L))
  list(cross_play = r$play, finish = finish,
       winner_before_trip = if (start > 1) rows[[start - 1]][[w]] else NA_integer_,
       scored_after = length(after) > 1)
}

game_row <- function(year, gid, path) {
  g <- parse_page(path)
  seg <- elam_segment(g$periods)
  if (!length(seg$before) || !length(seg$elam)) stop("empty segment: ", gid, call. = FALSE)
  last_b <- seg$before[[length(seg$before)]]
  sv <- last_b$v; sh <- last_b$h
  start_target <- max(sv, sh) + ELAM_MARGIN
  target <- if (!is.na(g$header_target)) g$header_target else start_target
  last_e <- seg$elam[[length(seg$elam)]]
  fv <- last_e$v; fh <- last_e$h
  winner <- if (fv > fh) "visitor" else "home"
  wf <- max(fv, fh); lf <- min(fv, fh)
  out <- tibble(
    year = year, game_id = gid, date = g$date, visitor = g$visitor, home = g$home,
    layout = seg$layout, start_visitor = sv, start_home = sh, start_target = start_target,
    header_target = g$header_target, target = target, final_visitor = fv, final_home = fh,
    winner = winner, winner_final = wf, loser_final = lf, status = "ok",
    need = NA_character_, finish = NA_character_, overshoot = wf - target,
    final_play = NA_character_)
  reasons <- character(0)
  if (!(wf >= target && target > lf)) {
    reasons <- "target not between the finals"
  } else if (!(wf - target >= 0 && wf - target <= 2)) {
    reasons <- "winner past the target by more than 2"
  } else {
    fp <- final_point(c(seg$before, seg$elam), target, winner)
    if (fp$scored_after) {
      reasons <- "winner scored after reaching the target"
    } else {
      need <- target - fp$winner_before_trip
      out$need <- if (need >= 3) "3+" else as.character(need)
      out$finish <- fp$finish
      out$final_play <- fp$cross_play
    }
  }
  if (length(reasons)) out$status <- paste0("target_unclear: ", paste(reasons, collapse = "; "))
  out
}

files <- sort(Sys.glob(file.path("data", "raw", "tbt", "pbp", "*", "*.html")))
games <- bind_rows(lapply(files, function(f) {
  game_row(as.integer(basename(dirname(f))), sub("\\.html$", "", basename(f)), f)
}))

# Join to R's catalogue on the date and the two finals; a shared date and
# score is settled by shared words in the team names, as in Python.
words <- function(...) {
  w <- unlist(regmatches(tolower(paste(...)), gregexpr("[a-z0-9]+", tolower(paste(...)))))
  unique(w[nchar(w) >= 3])
}
cat_r <- read_csv(file.path("output", "tbt_catalogue_r.csv"), progress = FALSE, show_col_types = FALSE,
                  col_types = cols(date = col_character(), .default = col_guess()))
cand <- games |>
  select(game_id, visitor, home, date, winner_final, loser_final) |>
  inner_join(cat_r |> transmute(date, winner_final = winner_score, loser_final = loser_score,
                                cat_row = row, cat_a = team_a, cat_b = team_b,
                                cat_scorer = scorer, cat_finish = finish),
             by = c("date", "winner_final", "loser_final"), relationship = "many-to-many")
picks <- cand |>
  rowwise() |>
  mutate(shared = length(intersect(words(visitor, home), words(cat_a, cat_b)))) |>
  ungroup() |>
  group_by(game_id) |>
  filter(n() == 1 | shared == max(shared)) |>
  ungroup()
stopifnot(!any(duplicated(picks$game_id)), !any(duplicated(picks$cat_row)))
games <- games |>
  left_join(picks |> select(game_id, cat_row, cat_scorer, cat_finish), by = "game_id",
            relationship = "one-to-one") |>
  arrange(game_id) |>
  mutate(agree = if_else(is.na(cat_finish), NA, cat_finish == finish))

write_csv(games, file.path("output", "tbt_games_r.csv"), na = "")
cat(sprintf("13_tbt_import (R): %d games, %d ok, %d matched to the catalogue; wrote output/tbt_games_r.csv\n",
            nrow(games), sum(games$status == "ok"), sum(!is.na(games$cat_row))))
