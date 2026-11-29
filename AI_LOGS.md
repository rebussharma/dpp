# AI Usage Log

Tools: Claude Code (+ Databricks AI Dev Kit), Claude chat for design review.

## By phase
| Phase | What AI did | What I did | Est. AI share |
|---|---|---|---|
| Planning & docs | Critiqued design,  grammar updates<br>Design critique caught 3 real concurrency bugs in confirm and release, including a transaction-timestamp race I fixed with a seat_count check. | Scope, data model decisions, concurrency design, diagram<br>Rejected 2 false positives (#4, #8), rejected the sessionStorage suggestion to keep things simple, and cut the cleanup job.<br>Created Mermaid ER Diagram | ~20% |
| Skeleton & deploy | built skeleton back end, frontend | code review, debugging | |
| Data layer / seed | | | |
| UI + read APIs | | | |
| Booking + concurrency | | | |
| Analytics job | Planned and wrote the 4 SQL files (setup, bronze, silver, gold) and the bundle job (3 SQL tasks, daily schedule, shared `snapshot_at` parameter, idempotent `REPLACE WHERE` writes); checked bundle field names against the schema/docs | Scope: layers, columns, PII exclusions, runs-as-me / no app grants<br>Chose daily over the 15-min schedule in assumptions (cost), excluded `confirmation_code` from bronze too, kept `fill_rate` booked-only | |
| README / tests | | | |

## Interventions (where I overrode or corrected AI)
| # | AI suggested | I changed it to | Why |
|---|---|---|---|
| 1 | Two stores: reference data in Delta synced to Postgres | All tables in Postgres, Delta for snapshots | Simpler; real FKs; matches how ticketing systems work |
| 2 | users table / seeded users | Guest checkout | No auth in scope apart from databricks; user table added nothing |
| 3 | booking_seats + showtime_seats | showtime_seats only, with booking_id | One source of truth for seat state |
| 4 | Price kept without seat types | Removed price | Revenue = occupancy × constant; no extra signal |

## Overall estimate
~X% of code lines AI-generated · ~100% of architecture decisions mine · N interventions logged.