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

counts <- function(frame, source) {
  out <- bind_rows(frame |> mutate(scope = "all"),
                   frame |> mutate(scope = as.character(year))) |>
    summarise(races = n(), ft = sum(finish == "ft"), two = sum(finish == "two"),
              three = sum(finish == "three"), .by = scope) |>
    mutate(source = source, ft_share = ft / races)
  w <- wilson(out$ft, out$races)
  out |> mutate(ft_lo = w$lo, ft_hi = w$hi) |>
    select(source, scope, races, ft, two, three, ft_share, ft_lo, ft_hi)
}

cat_r <- read_csv(file.path("output", "tbt_catalogue_r.csv"), progress = FALSE,
                  show_col_types = FALSE, col_types = cols(date = col_character(), .default = col_guess()))
games <- read_csv(file.path("output", "tbt_games_r.csv"), progress = FALSE, show_col_types = FALSE,
                  col_types = cols(need = col_character(), game_id = col_character(), .default = col_guess()))

ok <- games |> filter(status == "ok")
merged <- cat_r |>
  left_join(ok |> select(row = cat_row, pbp_finish = finish), by = "row", relationship = "one-to-one") |>
  mutate(catalogue_finish = finish, finish = coalesce(pbp_finish, finish))
differ <- merged |> filter(!is.na(pbp_finish), pbp_finish != catalogue_finish)

summ <- bind_rows(counts(merged, "tbt"), counts(ok, "tbt_pbp")) |> arrange(source, scope)
need <- ok |> summarise(races = n(), .by = c(need, finish)) |> arrange(need, finish)

write_csv(summ, file.path("output", "tbt_final_point_summary_r.csv"), na = "")
write_csv(need, file.path("output", "tbt_final_point_need_r.csv"), na = "")
cat(sprintf("16_tbt_final_point (R): %d summary rows, %d play-by-play finishes differ from the catalogue; wrote tbt_final_point_summary_r.csv and tbt_final_point_need_r.csv\n",
            nrow(summ), nrow(differ)))
