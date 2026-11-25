## Assumptions

Objective: Prototype movie seat-booking app deployed as a Databricks App

### In scope
- Stack
  - Frontend: React + CSS
  - Backend: Flask (REST API)
  - Deployment: Databricks App, Databricks Asset Bundles
  - Transactional store: Lakebase Postgres (holds, bookings)
  - Analytical store: Delta Lake in Unity Catalog (bronze > silver > gold)
  - Data movement: Lakeflow job (seed > Delta), synced tables (Delta > Postgres),
    CDC (bookings > Delta gold)

- Data (AI-generated seed data)
  - 2 theaters, each with a `city` attribute (no city table / location filtering)
  - 2 screens per theater, ~10 seats each (2 rows × 5 columns)
  - 3 movies total, scheduled via showtimes (2 showtimes per screen)
  - Price: $10 per each seat

- Booking rules
  - Seat flow: hold > confirm
  - Hold expires after 15 min (configurable; set to 1 min for demo)
  - Max 10 seats per booking,
  - No double booking: enforced in the database with UNIQUE(showtime_id, seat_id)
  - Guest checkout: customer name + email captured at confirm (no user accounts)
  - Each hold returns a server-generated reservation key; it's required to confirm or release. No session IDs or user accounts. Lost key -> hold expires after 15 min
  - Hold button disabled during request
  - Hold expiry is lazy (checked on read/write); no background job


- Time: all timestamps stored in UTC

### Out of scope (V2)
- Authentication / real user accounts
- Payments and pricing
- Cancellations and refunds
- Seat types (premium/accessible)
- Location-based search