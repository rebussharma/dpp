# AI Usage Log

Tools: Claude Code (+ Databricks AI Dev Kit) for building; Claude chat for design review and explanations.

## By phase
| Phase | What AI did | What I did | Est. AI share |
|---|---|---|---|
| Planning & docs | Drafted most doc text (api, architecture, table specs); design critique caught 3 real concurrency bugs in confirm/release, including a transaction-timestamp race fixed with a seat_count check | Scope, every data model and architecture decision, diagram, ER diagram; rejected 2 false positives (#4, #8), the sessionStorage idea, and the cleanup job | ~50% (text), decisions mine |
| Skeleton & deploy | Scaffolded Flask + React (Vite), app.yaml, databricks.yml, token-refreshing DB pool; wrote 001_init.sql and grants.sql and tested them on a local Postgres | Reviewed and ran migration/grants; debugged wrong-workspace CLI profile ("OAuth: User is not authorized"); found grants missing (I'd used the Lakebase project ID, not the app's service principal ID); caught a broken gunicorn target after a redeploy | ~85% |
| Data layer / seed | Wrote seed.sql; caught that relative timestamps break ON CONFLICT | Chose fixed Dec 26–31 dates; 10 numbered seats, no row labels; UNIQUE(title); diagnosed a city typo that silently left a theater with no screens | ~80% |
| UI + read APIs | Built /api/catalog, seat map endpoint, React views, styles | Pushed for loading the catalog once instead of fetching per click; removed unused endpoints; chose Vite after trying a no-build setup | ~90% |
| Booking + concurrency | Wrote hold/confirm/release transactions with race-safety comments, endpoints, pytest scenarios, hold/confirm UI with server-clock countdown, deployed race test script | Specified the concurrency rules (conditional UPDATE, lock booking, seat_count check, release only HELD seats); reviewed the SQL; chose reservation key over session ID; dropped idempotency keys; chose 404 vs 403 split; ran the race test on the deployed app (exactly 1 winner per seat) | ~90% (code), rules mine |
| Analytics job | Planned and wrote setup/bronze/silver/gold SQL and the bundle job (3 SQL tasks, daily schedule, shared snapshot_at, idempotent REPLACE WHERE writes) | Scope: layers, columns, PII exclusions, runs-as-me / no app grants; daily over 15-min (cost); excluded confirmation_code too; fill_rate booked-only; skipped the dashboard as out of scope | ~85% |
| README / tests | Drafted README sections, local run steps, test setup | Deploy notes, gotchas, learnings, final review | ~75% |

## Interventions (where I overrode or corrected AI)
| # | AI suggested | I changed it to | Why |
|---|---|---|---|
| 1 | Reference data in Delta, synced to Postgres | All tables in Postgres, Delta for snapshots | Simpler; real FKs; matches how ticketing systems work |
| 2 | users table / seeded users | Guest checkout | No auth in scope; a user table added nothing |
| 3 | booking_seats + showtime_seats | showtime_seats only, with booking_id | One source of truth for seat state |
| 4 | Price without seat types | Removed price | Revenue = occupancy × constant; no extra signal |
| 5 | Per-tab session ID for hold ownership | Server-issued reservation key | Simplest of the three options |
| 6 | Idempotency keys on holds | Dropped; disable buttons during requests | DB already prevents double booking; worst case is a 15-min orphaned hold |
| 7 | Relative showtimes + "no future showtimes" guard | Fixed Dec 26–31 dates | One-time demo seed; predictable data |
| 8 | No-build React (CDN + htm) | Vite + JSX, built locally | Standard React setup; easier for others to read |
| 9 | Separate gunicorn.conf.py | One-line command in app.yaml | Unnecessary file |
| 10 | Fetch on every click | Catalog loaded once, only seat map fetched live | Data is small and static; seat status is the only live data |
| 11 | Row labels (A–F) + 60 seats | 10 numbered seats per screen | Leaner seed and UI |
| 12 | AI/BI dashboard | Skipped | Over-engineering for this scope; gold table proves the pipeline |

## What AI caught that I missed
- 3 race conditions in confirm/release (late confirm after takeover, release on confirmed, transaction-timestamp partial takeover)
- Relative timestamps defeat ON CONFLICT
- Locking by booking_id + key together made 403 INVALID_KEY unreachable
- Local DB tests guarded so they can never run against Lakebase

## Where AI got it wrong
- gunicorn target changed to `create_app` without parentheses → every request 500 on the deployed app (local Flask didn't catch it)
- Over-engineered config (separate gunicorn file)

## Overall estimate
~85% of code lines AI-generated · ~100% of architecture and concurrency decisions mine · 12 interventions logged.