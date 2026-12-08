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
| NBA liveData play-by-play, every playoff game (314: the 297 above plus 17 WNBA 2026) | https://nba-prod-us-east-1-mediaops-stats.s3.amazonaws.com/{NBA,WNBA}/liveData/playbyplay/playbyplay_{gameId}.json | unverified: NBA.com terms of use govern; no license on the bucket | no (personal research) | no: kept in `data/raw/live/`, gitignored | October 19, 2026 | `data/raw/live/*.json` (`python/00_fetch_live.py`) |
| NBA liveData play-by-play, regular season (second feed) | same bucket, cached by playbyplay-study | as above | no | no | October 2026 | `../playbyplay-study/data/pbpstats_live/pbp/live_*.json` |
| LeagueGameLog team-game finals, all eleven league-seasons plus WNBA 2026 playoffs | https://stats.nba.com/stats/leaguegamelog (harvested by playoff-series-study) | unverified: NBA.com terms of use | no | no | October 2026 | `../playoff-series-study/data/raw/gamelogs/*_{rs,po}.csv` |
| pbpstats possession tables, same six regular seasons | built by playbyplay-study with the `pbpstats` library | `pbpstats` library: MIT (unverified for this note); data as above | no | no | October 2026 | `../playbyplay-study/data/possessions/*.parquet` |
| TBT play-by-play, 2024 to 2026 (144 games listed) | https://tbt.prestosports.com/sports/mbkb/2025/schedule | Terms of Use, February 13, 2026: "Use any robot, spider, or other automatic device, process, or means to access the Site for any purpose" is prohibited without "our prior written consent"; personal, non-commercial use only | no | no | not retrieved: consent requested by email December 8, 2026, no answer yet | none |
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
