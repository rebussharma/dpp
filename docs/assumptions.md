## Assumptions

Objective: Prototype movie seat-booking app deployed as a Databricks App

### In scope
- Stack
  - Frontend: React + CSS
  - Backend: Flask (REST API)
  - Deployment: Databricks App, Databricks Asset Bundles
  - Transactional store: Lakebase Postgres — all 7 tables (source of truth), seeded by script
  - Analytical store: Delta Lake in Unity Catalog (bronze > silver > gold.showtime_occupancy)
  - Data movement: scheduled Lakeflow job snapshots Lakebase > Delta (daily at 06:00 UTC, plus manual runs);
    Lakebase database registered in Unity Catalog

- Data (AI-generated seed data)
  - 2 theaters, each with a `city` attribute (no city table / location filtering)
  - 2 screens per theater, 10 seats each, numbered 1–10 (displayed as 2 rows of 5)
  - 3 movies total, scheduled via showtimes (2 showtimes per screen)

- Booking rules
  - Seat flow: hold > confirm
  - Hold expires after 15 min (configurable; set to 1 min for demo)
  - Max 10 seats per booking,
  - No double booking: The conditional UPDATE on showtime_seats, + row locks and the seat_count check, prevents double booking.
  - Guest checkout: customer name + email captured at confirm (no user accounts)
  - Each hold returns a server-generated reservation key; it's required to confirm or release. No session IDs or user accounts. Lost key -> hold expires after 15 min
  - Hold, Confirm and Release buttons disabled during their request
  - Hold expiry is lazy (checked on read/write); Expired holds are derived on read, never stored; no cleanup job
  - No holds/bookings on showtimes that have already started


- Time: all timestamps stored in UTC

### Stretch
- AI/BI dashboard on gold.showtime_occupancy

### Out of scope (V2)
- Authentication / real user accounts
    Note: Guest user do require databrics auth
- Payments and pricing
- Cancellations and refunds
- Seat types (premium/accessible)
- Location-based search