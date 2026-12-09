# Import TBT's Elam Ending All-Time Catalogue: the R implementation, written
# from the rules in docs/design.md (December 9, 2026) and
# python/15_tbt_catalogue.py's docstring. It reads the raw PDF itself with
# pdftools, never a table Python built. python/03_reconcile.py compares
# output/tbt_catalogue_r.csv with output/tbt_catalogue.csv cell by cell.
#
# Run from the repo root:  Rscript R/15_tbt_catalogue.R

source(file.path("R", "elam_rules.R"))

pdf <- file.path("data", "raw", "tbt", "elam_catalogue_2026-12-09.pdf")

# Sheet quirks (December 9, 2026): NO. skips 427 to 473 and repeats 474;
# row 402 is dated 7/23/22 under TBT 2023 and row 543 7/24/24 (TBT's own
# play-by-play page says July 29, 2024): typos corrected here openly.
expected_missing <- 427:473
expected_repeated <- 474L
date_fixes <- c("402" = "2023-07-23", "543" = "2024-07-29")

shot_map <- c(
  "free throw" = "ft",
  "three" = "three", "three-pointer" = "three", "thee" = "three",
  "lay-up" = "two", "layup" = "two", "two-point layup" = "two",
  "two-point jumper" = "two", "mid-range" = "two", "mid-range jumper" = "two",
  "mid-range fade" = "two", "dunk" = "two", "put-back dunk" = "two",
  "follow-up dunk" = "two", "floater" = "two", "runner" = "two",
  "alley-oop" = "two", "tip-in" = "two", "two-point tip-in" = "two",
  "put-back tip" = "two", "hook shot" = "two", "goaltending" = "two"
)

lines <- unlist(strsplit(pdftools::pdf_text(pdf), "\n"))
lines <- sub("^\f", "", lines)
numbered <- lines[grepl("^\\s*[0-9]{1,3}\\s", lines)]

row_re <- "^\\s*([0-9]{1,3})\\s+(\\S+)\\s+(TBT Jamboree|TBT [0-9]{4}|CEBL [0-9]{4}|NBA All-Star [0-9]+)\\s+(.*?)\\s*$"
body_re <- "^(.*?)\\s+([0-9]+)\\s*-\\s*([0-9]+)\\s+(.*)$"

stop_if <- function(cond, msg) if (cond) stop(msg, call. = FALSE)

split_tail <- function(tail) {
  tail <- trimws(tail)
  parts <- strsplit(tail, "\\s{2,}")[[1]]
  if (length(parts) == 2) return(parts)
  low <- tolower(tail)
  for (shot in names(shot_map)[order(-nchar(names(shot_map)))]) {
    if (endsWith(low, paste0(" ", shot))) {
      cut <- nchar(tail) - nchar(shot)
      return(c(trimws(substr(tail, 1, cut)), substr(tail, cut + 1, nchar(tail))))
    }
  }
  stop("cannot split scorer and shot type: ", tail, call. = FALSE)
}

split_teams <- function(m) {
  t <- strsplit(m, "\\s+[vV][sS]\\.?\\s+|\\s+[vV][sS]\\.(?=\\S)", perl = TRUE)[[1]]
  if (length(t) == 1) t <- strsplit(m, "\\s+v\\s+")[[1]]
  t
}

parse_date <- function(txt, year) {
  p <- as.integer(strsplit(txt, "/")[[1]])
  y <- if (length(p) < 3) year else p[3]
  if (y < 100) y <- y + 2000L
  sprintf("%04d-%02d-%02d", y, p[1], p[2])
}

rows <- list()
numbers <- integer(0)
events <- character(0)
for (i in seq_along(numbered)) {
  m <- regmatches(numbered[i], regexec(row_re, numbered[i], perl = TRUE))[[1]]
  stop_if(length(m) == 0, paste("unparsed catalogue row:", numbered[i]))
  no <- as.integer(m[2]); event <- m[4]; body <- m[5]
  numbers <- c(numbers, no); events <- c(events, event)
  if (startsWith(event, "CEBL") || startsWith(event, "NBA")) next
  b <- regmatches(body, regexec(body_re, body, perl = TRUE))[[1]]
  stop_if(length(b) == 0, paste("no score in row", no))
  teams <- trimws(split_teams(trimws(b[2])))
  stop_if(length(teams) != 2, paste("matchup is not two teams in row", no))
  teams <- sub("^\\([0-9]+\\)\\s*", "", teams)
  st <- split_tail(b[5])
  key <- tolower(trimws(st[2]))
  stop_if(!key %in% names(shot_map), paste("unknown shot type in row", no, st[2]))
  year <- if (event == "TBT Jamboree") 2017L else as.integer(substr(sub(".* ", "", event), 1, 4))
  sa <- as.integer(b[3]); sb <- as.integer(b[4])
  d <- if (as.character(no) %in% names(date_fixes)) date_fixes[[as.character(no)]] else parse_date(m[3], year)
  rows[[length(rows) + 1]] <- tibble(
    row = i, no = no, date = d, year = year, event = event,
    team_a = teams[1], team_b = teams[2], score_a = sa, score_b = sb,
    winner_score = max(sa, sb), loser_score = min(sa, sb),
    scorer = st[1], shot_raw = trimws(st[2]), finish = unname(shot_map[key])
  )
}
cat_r <- bind_rows(rows)

# Checks, the same as python/15_tbt_catalogue.py's problems_in().
missing <- setdiff(seq_len(max(numbers)), numbers)
repeated <- sort(unique(numbers[duplicated(numbers)]))
stop_if(!identical(as.integer(missing), expected_missing) ||
          !identical(as.integer(repeated), expected_repeated),
        "sheet numbering changed")
held_cebl <- sum(startsWith(events, "CEBL"))
held_nba <- sum(startsWith(events, "NBA"))
stop_if(nrow(cat_r) + held_cebl + held_nba != length(numbered), "rows not accounted for")
stop_if(any(cat_r$score_a == cat_r$score_b), "a tied final score")
stop_if(any(as.integer(substr(cat_r$date, 1, 4)) != cat_r$year), "a row dated outside its event year")

write_csv(cat_r, file.path("output", "tbt_catalogue_r.csv"), na = "")
cat(sprintf("15_tbt_catalogue (R): PASSED (%d rows read; TBT kept %d; CEBL held out %d; All-Star excluded %d); wrote output/tbt_catalogue_r.csv\n",
            length(numbered), nrow(cat_r), held_cebl, held_nba))
