## Data Model

# Transactional Tables
- theaters: Movie building within a location with many screens
- screens: Auditorium with physical seats and multiple showtimes
- seats: Physical seat in the auditorium
- showtimes: Time a movie is played, each showtime has multiple showtime_seats that can be booked
- showtime_seats: Available seat for booking for the showtime
- movies: a movie can be played in multiple times
- bookings: a showtime can have many bookings
            a booking can have multiple showtime_seats

# Relationships:
- theaters 1-N screens
- screens 1-N seats (seats are physically located within each screen/auditorium)
- movies 1-N showtimes
- screens 1-N showtimes
- showtimes 1-N showtime_seats
- seats 1-N showtime_seats
- showtimes 1-N bookings
- bookings 1-N showtime_seats

# Delta Lake
- Schedules analytical snapshot of transactional tables are sent to delta lake
- bronze - raw snapshots of the Lakebase tables
    - exclude: reservation keys, emails, names and confirmation codes
- silver - cleaned, typed current state
- gold.showtime_occupancy
  - showtime_id - BIGINT
  - movie_title - STRING
  - theater_name - STRING
  - city - STRING
  - starts_at - TIMESTAMP
  - seats_total - INT
  - seats_booked - INT
  - seats_held - INT
    - count only UNEXPIRED hold
  - fill_rate - DOUBLE
  - snapshot_at - TIMESTAMP
  - Write mode: append one row per showtime per snapshot; queries for current state use the latest snapshot_at


# movies
- movie_id - BIGINT, PK, identity
- title - TEXT, NOT NULL
- UNIQUE(title)

# theaters
- theater_id - BIGINT, PK, identity
- name - TEXT, NOT NULL
- city - TEXT, NOT NULL
UNIQUE(name, city)

# screens
- screen_id - BIGINT, PK, identity
- theater_id - BIGINT, FK -> theaters, NOT NULL
- name - TEXT, NOT NULL
- UNIQUE(theater_id, name)

# seats
- seat_id - BIGINT, PK, identity
- screen_id - BIGINT, FK -> screens, NOT NULL
- seat_number - INT, NOT NULL (1–10)
- UNIQUE(screen_id, seat_number)

# showtimes
- showtime_id - BIGINT, PK, identity
- movie_id - BIGINT, FK -> movies, NOT NULL
- screen_id - BIGINT, FK -> screens, NOT NULL
- starts_at - TIMESTAMPTZ, NOT NULL (UTC)
- UNIQUE(screen_id, starts_at)

# bookings
- booking_id - UUID, PK, default gen_random_uuid()
- showtime_id - BIGINT, FK -> showtimes, NOT NULL
- status - TEXT, NOT NULL, CHECK IN ('HELD', 'CONFIRMED', 'RELEASED')
- reservation_key — TEXT, NOT NULL, UNIQUE (server-generated secret)
- customer_name - TEXT, NULL until confirmed
- customer_email - TEXT, NULL until confirmed
- confirmation_code - TEXT, UNIQUE, NULL until confirmed
- expires_at - TIMESTAMPTZ, NOT NULL (hold deadline)
- created_at - TIMESTAMPTZ, NOT NULL, default now()
- confirmed_at - TIMESTAMPTZ, NULL until confirmed
- seat_count — INT, NOT NULL, CHECK (seat_count BETWEEN 1 AND 10)
- CHECK: status = 'CONFIRMED' -> customer_name, customer_email, confirmation_code, confirmed_at NOT NULL
- Expired is derived on read, not stored or CHECKed: status = 'HELD' AND expires_at <= now()

# showtime_seats
- showtime_id - BIGINT, FK -> showtimes
- seat_id - BIGINT, FK -> seats
- status - TEXT, NOT NULL, default 'AVAILABLE', CHECK IN ('AVAILABLE', 'HELD', 'BOOKED')
- booking_id - UUID, FK -> bookings, NULL when AVAILABLE
- held_until - TIMESTAMPTZ, NULL unless HELD
- updated_at - TIMESTAMPTZ, NOT NULL, default now()
- PK(showtime_id, seat_id)
- INDEX on booking_id
- CHECK: AVAILABLE -> booking_id NULL; HELD -> booking_id and held_until NOT NULL; BOOKED -> booking_id NOT NULL; held_until IS NULL unless HELD

# Status values
- bookings: HELD -> CONFIRMED, or HELD -> RELEASED (expired = HELD past expires_at, derived on read)
- showtime_seats: AVAILABLE -> HELD -> BOOKED, or HELD -> AVAILABLE (expired / released)


# Ownership and grants
- Migrations are run by the developer, who owns the tables; GRANTs to the app's service principal are scripted:
  - USAGE on the schema
  - SELECT on movies, theaters, screens, seats, showtimes
  - SELECT, INSERT, UPDATE on bookings and showtime_seats

# Important facts
- Seat vs Availablity: A seat is a physical location, availability is tied with showtime for each seat
- NO double booking: holding a seat is a single conditional UPDATE on showtime_seats
                - Only success if AVAILABLE or HELD-but-expired. 
                - Postgres row locks guarantee only one request wins.
- Hold expiry: keeps the race check to one table.
- Guest checkout/ no users table: customer details stored on bookings at confirmation.
- Postgres as source of truth, Delta for analytics

# ER diagram
```mermaid
erDiagram
    theaters ||--o{ screens : has
    screens ||--o{ seats : contains
    movies ||--o{ showtimes : "shown in"
    screens ||--o{ showtimes : hosts
    showtimes ||--o{ showtime_seats : offers
    seats ||--o{ showtime_seats : "offered as"
    showtimes ||--o{ bookings : receives
    bookings |o--o{ showtime_seats : "holds or books"

    movies {
        BIGINT movie_id PK
        TEXT title UK
    }
    theaters {
        BIGINT theater_id PK
        TEXT name "UNIQUE(name, city)"
        TEXT city "UNIQUE(name, city)"
    }
    screens {
        BIGINT screen_id PK
        BIGINT theater_id FK "UNIQUE(theater_id, name)"
        TEXT name "UNIQUE(theater_id, name)"
    }
    seats {
        BIGINT seat_id PK
        BIGINT screen_id FK "UNIQUE(screen_id, seat_number)"
        INT seat_number "1-10; UNIQUE(screen_id, seat_number)"
    }
    showtimes {
        BIGINT showtime_id PK
        BIGINT movie_id FK
        BIGINT screen_id FK "UNIQUE(screen_id, starts_at)"
        TIMESTAMPTZ starts_at "UTC; UNIQUE(screen_id, starts_at)"
    }
    bookings {
        UUID booking_id PK
        BIGINT showtime_id FK
        TEXT status "HELD, CONFIRMED, RELEASED"
        TEXT reservation_key UK
        TEXT customer_name "NULL until confirmed"
        TEXT customer_email "NULL until confirmed"
        TEXT confirmation_code UK "NULL until confirmed"
        TIMESTAMPTZ expires_at "hold deadline"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ confirmed_at "NULL until confirmed"
        INT seat_count "1-10"
    }
    showtime_seats {
        BIGINT showtime_id PK, FK
        BIGINT seat_id PK, FK
        TEXT status "AVAILABLE, HELD, BOOKED"
        UUID booking_id FK "NULL when AVAILABLE"
        TIMESTAMPTZ held_until "NULL unless HELD"
        TIMESTAMPTZ updated_at
    }
```
