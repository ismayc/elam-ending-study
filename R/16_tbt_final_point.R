# How often a free throw ends a real Elam ending, TBT 2017 to 2026: the R
# implementation of python/16_tbt_final_point.py, from R's own tables
# (tbt_catalogue_r.csv, tbt_games_r.csv). python/03_reconcile.py compares the
# outputs cell by cell.
#
# Run from the repo root:  Rscript R/16_tbt_final_point.R

source(file.path("R", "elam_rules.R"))

Z <- 1.96

wilson <- function(k, n) {
  p <- k / n
  centre <- (p + Z^2 / (2 * n)) / (1 + Z^2 / n)
  half <- Z * sqrt(p * (1 - p) / n + Z^2 / (4 * n^2)) / (1 + Z^2 / n)
  list(lo = centre - half, hi = centre + half)
}

# TBT's rule periods (TBT, December 27, 2026: the bonus-foul change took
# effect in 2020). "2020-2026" is the main TBT figure.
periods <- list("2017-2019" = c(2017, 2019), "2020-2026" = c(2020, 2026))

counts <- function(frame, source, periods = list()) {
  by_period <- lapply(names(periods), function(k) {
    frame |> filter(year >= periods[[k]][1], year <= periods[[k]][2]) |> mutate(scope = k)
  })
  out <- bind_rows(c(list(frame |> mutate(scope = "all"),
                          frame |> mutate(scope = as.character(year))), by_period)) |>
    summarise(races = n(), ft = sum(finish == "ft"), two = sum(finish == "two"),
              three = sum(finish == "three"), .by = scope) |>
    mutate(source = source, ft_share = ft / races)
  w <- wilson(out$ft, out$races)
  out |> mutate(ft_lo = w$lo, ft_hi = w$hi) |>
    select(source, scope, races, ft, two, three, ft_share, ft_lo, ft_hi)
}

# Later minus earlier free-throw share, with the Newcombe hybrid score
# interval built from the two Wilson intervals (Newcombe 1998, method 10).
rule_difference <- function(summ, later = "2020-2026", earlier = "2017-2019") {
  a <- summ |> filter(source == "tbt", scope == later)
  b <- summ |> filter(source == "tbt", scope == earlier)
  stopifnot(nrow(a) == 1, nrow(b) == 1)
  d <- a$ft_share - b$ft_share
  tibble(later = later, earlier = earlier, later_ft = a$ft, later_races = a$races,
         earlier_ft = b$ft, earlier_races = b$races, diff = d,
         diff_lo = d - sqrt((a$ft_share - a$ft_lo)^2 + (b$ft_hi - b$ft_share)^2),
         diff_hi = d + sqrt((a$ft_hi - a$ft_share)^2 + (b$ft_share - b$ft_lo)^2))
}

# Run from the repo root as a script; tests/R sources only the functions.
if (sys.nframe() == 0) {

cat_r <- read_csv(file.path("output", "tbt_catalogue_r.csv"), progress = FALSE,
                  show_col_types = FALSE, col_types = cols(date = col_character(), .default = col_guess()))
games <- read_csv(file.path("output", "tbt_games_r.csv"), progress = FALSE, show_col_types = FALSE,
                  col_types = cols(need = col_character(), game_id = col_character(), .default = col_guess()))

ok <- games |> filter(status == "ok")
merged <- cat_r |>
  left_join(ok |> select(row = cat_row, pbp_finish = finish), by = "row", relationship = "one-to-one") |>
  mutate(catalogue_finish = finish, finish = coalesce(pbp_finish, finish))
differ <- merged |> filter(!is.na(pbp_finish), pbp_finish != catalogue_finish)

summ <- bind_rows(counts(merged, "tbt", periods), counts(ok, "tbt_pbp")) |> arrange(source, scope)
need <- ok |> summarise(races = n(), .by = c(need, finish)) |> arrange(need, finish)

write_csv(summ, file.path("output", "tbt_final_point_summary_r.csv"), na = "")
write_csv(need, file.path("output", "tbt_final_point_need_r.csv"), na = "")
write_csv(rule_difference(summ), file.path("output", "tbt_rule_difference_r.csv"), na = "")
cat(sprintf("16_tbt_final_point (R): %d summary rows, %d play-by-play finishes differ from the catalogue; wrote tbt_final_point_summary_r.csv, tbt_rule_difference_r.csv, and tbt_final_point_need_r.csv\n",
            nrow(summ), nrow(differ)))
}
