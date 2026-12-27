# The same hand-checked cases as tests/python/test_tbt_final_point.py, for
# the functions in R/16_tbt_final_point.R.
# Run from the repo root: Rscript -e 'testthat::test_dir("tests/R")'
suppressPackageStartupMessages(library(testthat))
root <- getwd()
if (!file.exists(file.path(root, "R/16_tbt_final_point.R"))) root <- normalizePath(file.path(root, "..", ".."))
old <- setwd(root)
source(file.path(root, "R/16_tbt_final_point.R"))
setwd(old)

frame <- function(years, finishes) tibble(year = as.integer(years), finish = finishes)

test_that("period rows split at 2020", {
  out <- counts(frame(c(2019, 2019, 2020, 2020, 2026, 2017),
                      c("ft", "two", "ft", "three", "two", "ft")), "tbt", periods)
  g <- function(s) unlist(out[out$scope == s, c("races", "ft")])
  expect_equal(unname(g("2017-2019")), c(3, 2))
  expect_equal(unname(g("2020-2026")), c(3, 1))
  expect_equal(unname(g("all")), c(6, 3))
  expect_equal(unname(g("2020")), c(2, 1))
})

test_that("period bounds are inclusive", {
  out <- counts(frame(c(2016, 2017, 2026, 2027), c("ft", "ft", "two", "ft")), "tbt", periods)
  expect_equal(out$races[out$scope == "2017-2019"], 1)
  expect_equal(out$races[out$scope == "2020-2026"], 1)
})

test_that("no period rows without periods", {
  out <- counts(frame(c(2024, 2025), c("ft", "two")), "tbt_pbp")
  expect_equal(sort(out$scope), c("2024", "2025", "all"))
})

test_that("Newcombe interval matches the published example", {
  # Newcombe (1998), 56/70 vs 48/80, method 10: 0.0524 to 0.3339.
  f <- frame(c(rep(2021, 70), rep(2018, 80)),
             c(rep("ft", 56), rep("two", 14), rep("ft", 48), rep("two", 32)))
  d <- rule_difference(counts(f, "tbt", periods))
  expect_equal(d$diff, 0.2, tolerance = 1e-12)
  expect_equal(d$diff_lo, 0.0524, tolerance = 5e-5)
  expect_equal(d$diff_hi, 0.3339, tolerance = 5e-5)
  expect_equal(c(d$later_ft, d$later_races, d$earlier_ft, d$earlier_races), c(56, 70, 48, 80))
})

test_that("difference is later minus earlier", {
  f <- frame(c(rep(2022, 10), rep(2019, 10)),
             c(rep("two", 9), "ft", rep("ft", 5), rep("two", 5)))
  d <- rule_difference(counts(f, "tbt", periods))
  expect_equal(d$diff, -0.4)
  expect_true(d$diff_lo < d$diff && d$diff < d$diff_hi)
})

test_that("catalogue summary carries both period rows", {
  summ <- bind_rows(counts(frame(c(2019, 2020, 2024), c("ft", "two", "ft")), "tbt", periods),
                    counts(frame(2024, "ft"), "tbt_pbp"))
  expect_equal(summ$races[summ$source == "tbt" & summ$scope == "2020-2026"], 2)
  expect_false(any(summ$source == "tbt_pbp" & summ$scope == "2020-2026"))
  expect_equal(nrow(rule_difference(summ)), 1)
})
