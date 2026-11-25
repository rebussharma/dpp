# AI Usage Log

Tools: Claude Code (+ Databricks AI Dev Kit), Claude chat for design review.

## By phase
| Phase | What AI did | What I did | Est. AI share |
|---|---|---|---|
| Planning & docs | Critiqued design,  grammar updates | Scope, data model decisions, concurrency design, diagram | ~20% |
| Skeleton & deploy | | | |
| Data layer / seed | | | |
| UI + read APIs | | | |
| Booking + concurrency | | | |
| Analytics job | | | |
| README / tests | | | |

## Interventions (where I overrode or corrected AI)
| # | AI suggested | I changed it to | Why |
|---|---|---|---|
| 1 | Two stores: reference data in Delta synced to Postgres | All tables in Postgres, Delta for snapshots | Simpler; real FKs; matches how ticketing systems work |
| 2 | users table / seeded users | Guest checkout | No auth in scope; user table added nothing |
| 3 | booking_seats + showtime_seats | showtime_seats only, with booking_id | One source of truth for seat state |
| 4 | Price kept without seat types | Removed price | Revenue = occupancy × constant; no extra signal |

## Overall estimate
~X% of code lines AI-generated · ~100% of architecture decisions mine · N interventions logged.