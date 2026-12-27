# Data sources

One row per dataset. A dataset is not used until its **License** cell is filled
from the source's own page (quote it), or marked "unverified" with the reason.
Raw play-by-play stays local (`data/raw/` and the sibling cache are
gitignored); the repo publishes only derived, game-level results, the same
rule the playoff-series and contract-year studies follow.

| Dataset | URL | License (quoted) | Commercial use | Redistribution | Retrieved | Local file |
|---|---|---|---|---|---|---|
| Regular-season `PlayByPlayV3`, NBA 2023-24 to 2025-26 and WNBA 2024 to 2026 (4,546 games) | https://stats.nba.com/stats/playbyplayv3 (harvested by playbyplay-study) | unverified: NBA.com terms of use govern the underlying data; no explicit license on the endpoint. Not redistributed here | no (personal research) | no: raw rows stay local, derived results only | harvested by playbyplay-study, July to October 2026 | `../playbyplay-study/data/raw_pbp/*.parquet` (read in place) |
| Playoff `PlayByPlayV3` archives, NBA 2023-24 to 2025-26 and WNBA 2024, 2025 (`nbastatsv3_po_*`) | https://github.com/shufinskiy/nba_data | Repository: "Apache License 2.0" (GitHub license metadata). The rows themselves come from stats.nba.com, so NBA.com terms still govern the data: unverified | no (personal research) | no: kept in `data/raw/`, gitignored | October 19, 2026 | `data/raw/nbastatsv3_po_2023.tar.xz` and four more (sha256 in `data/raw_checksums.txt`) |
| NBA liveData play-by-play, every playoff game (320: the 297 above plus 23 WNBA 2026) | https://nba-prod-us-east-1-mediaops-stats.s3.amazonaws.com/{NBA,WNBA}/liveData/playbyplay/playbyplay_{gameId}.json | unverified: NBA.com terms of use govern; no license on the bucket | no (personal research) | no: kept in `data/raw/live/`, gitignored | October 19, 2026; 2026 WNBA Finals Games 2 to 7 on November 1, 2026 | `data/raw/live/*.json` (`python/00_fetch_live.py`) |
| NBA liveData play-by-play, regular season (second feed) | same bucket, cached by playbyplay-study | as above | no | no | October 2026 | `../playbyplay-study/data/pbpstats_live/pbp/live_*.json` |
| LeagueGameLog team-game finals, all eleven league-seasons plus WNBA 2026 playoffs | https://stats.nba.com/stats/leaguegamelog (harvested by playoff-series-study) | unverified: NBA.com terms of use | no | no | October 2026 | `../playoff-series-study/data/raw/gamelogs/*_{rs,po}.csv` |
| pbpstats possession tables, same six regular seasons | built by playbyplay-study with the `pbpstats` library | `pbpstats` library: MIT (unverified for this note); data as above | no | no | October 2026 | `../playbyplay-study/data/possessions/*.parquet` |
| TBT play-by-play, 2024 to 2026 | https://tbt-stats.com (redirects to https://tbt.prestosports.com/sports/mbkb/2025/schedule) | Terms of Use, February 13, 2026, forbid automated access without "our prior written consent". Written consent: TBT Info, email of December 8, 2026: "We consent." (reply to Chester's request to read each play-by-play page once, slowly, and publish game-level results crediting TBT); TBT asks for the analysis when complete | no | game-level derived results only, TBT credited | December 9, 2026, under that consent (144 game pages: 63 from 2024, 60 from 2025, and 21 from 2026) | data/raw/tbt/pbp/ (gitignored) |
| TBT Elam Ending All-Time Catalogue (634 rows: TBT 2017 Jamboree and 2018 to 2026, CEBL 2020-2021, NBA All-Star) | sent by Freddy Stanley, TBT, by email December 9, 2026 (PDF export of TBT's Google Sheet) | provided by TBT under the December 8, 2026 consent above | no | per-game TBT rows published, scorer names included (Chester's decision, December 9, 2026); CEBL rows held out until TBT or CEBL says they may be used; All-Star rows excluded | December 9, 2026 | data/raw/tbt/elam_catalogue_2026-12-09.pdf (gitignored; sha256 in data/raw_checksums.txt) |
| TBT Elam Ending All-Time Catalogue, TBT rows only (505 rows), CSV and Excel | sent by Freddy Stanley, TBT, by email December 9, 2026 (second email) | provided by TBT under the December 8, 2026 consent above | no | used as a row-by-row cross-check of the PDF parse; agrees on every row and field | December 9, 2026 | data/raw/tbt/elam_catalogue_2026-12-09.csv and .xlsx (gitignored; sha256 in data/raw_checksums.txt) |
| TBT Elam Ending rule (trigger and target settings) | https://www.espn.com/espn/story/_/id/28835203/the-basketball-tournament-changing-rules-curb-free-throws-ending-game (Zach Lowe, ESPN, March 4, 2020) | a news article, cited for the rule only: "The TBT's target score is calculated by adding eight points to the leading team's score at the first stoppage" inside the four-minute mark of the fourth quarter; from 2020, a team fouled in the bonus during the Elam Ending gets one free throw and keeps possession. Earlier settings are unverified: Wikipedia's Elam Ending page (https://en.wikipedia.org/wiki/Elam_Ending) says the target was leader + 7 "originally" and leader + 8 "since 2019", citing TBT's 2019 rules page, which could not be fetched here. No TBT rules page for 2017 or 2018 was found | n/a | n/a | December 25, 2026 | none |
| TBT bonus-foul rule in the Elam Ending, from 2020 | personal communication from TBT, email to Chester of December 27, 2026 (reply to his question about the rule) | cited for the rule only: "And I want to make sure you are aware that we altered the rules beginning in 2020 to award one free throw and the ball during on the floor fouls in the bonus during Elam Ending." TBT added that the change should have meant fewer games ending at the free-throw line, so the data should go back only to 2020. This confirms the ESPN row above and is why the main TBT figure is 2020 to 2026 | n/a | n/a | December 27, 2026 | none |
| CEBL play-by-play | https://www.cebl.ca/games (data from api.data.cebl.ca) | unverified: the API answers "Unauthorized" without the site's key | no | no | not retrieved: access requested by email December 8, 2026, no answer yet | none |

## Notes

- Playoff archive coverage was checked against playoff-series-study's
  `LeagueGameLog` table on October 19, 2026: 82, 84, and 85 NBA games and 22
  and 24 WNBA games, equal game for game.
- WNBA 2026 playoffs are not in the V3 archive and the NBA stats hosts are
  did not answer from the machines used (stats hosts time out, cdn.nba.com
  returns 403), but the liveData bucket answers, so those games come from
  liveData. The 2026 WNBA Finals were in progress on October 19, 2026 (Game 1
  on October 17). They ended October 31 in seven games; `00_fetch_live.py`
  fetched Games 2 to 7 from the same bucket on November 1, 2026, and
  `EXPECTED["10426"]` in `01_import.py` is 23, the full postseason.
