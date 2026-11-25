## Assumptions

# Transactional Tables
- theater: Movie building within a location with many screens
    - attributes:
- screens: Auditorium with physical seats and multiple showtimes
- seats: Physical seat in the auditorium
- showtimes: Time a movie is played, each showtime has multiple showtime_seats that can be booked
- shoetime_seat: Available seat for booking for the showtime
- movie: a movie can be played in multiple times
- bookings: a showtime can have many bookings
            a booking can have multiple showtime_seats

# Relationships:
- theater 1-N screens
- screens 1-N seats (seats are physically located within each screen/auditorium)
- movies 1-N showtimes
- screen 1-N showtimes
- showtimes 1-N showtimes_seat
- seats 1-N showtimes_seat
- showtimes 1-N bookings
- bookings 1-N showtime_seats

# Delta Lake
- Schedules analytical snapshot of transactional tables are sent to delta lake
- bronze - raw snapshots of the Lakebase tables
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
  - fill_rate - DOUBLE
  - snapshot_at - TIMESTAMP


# movies
- movie_id - BIGINT, PK, identity
- title - TEXT, NOT NULL

# theaters
- theater_id - BIGINT, PK, identity
- name - TEXT, NOT NULL
- city - TEXT, NOT NULL

# screens
- screen_id - BIGINT, PK, identity
- theater_id - BIGINT, FK -> theaters, NOT NULL
- name - TEXT, NOT NULL
- UNIQUE(theater_id, name)

# seats
- seat_id - BIGINT, PK, identity
- screen_id - BIGINT, FK -> screens, NOT NULL
- seat_number - INT, NOT NULL (1–10)
- UNIQUE(screen_id, row_label, seat_number)

# showtimes
- showtime_id - BIGINT, PK, identity
- movie_id - BIGINT, FK -> movies, NOT NULL
- screen_id - BIGINT, FK -> screens, NOT NULL
- starts_at - TIMESTAMPTZ, NOT NULL (UTC)
- UNIQUE(screen_id, starts_at)

# bookings
- booking_id - UUID, PK, default gen_random_uuid()
- showtime_id - BIGINT, FK -> showtimes, NOT NULL
- status - TEXT, NOT NULL, CHECK IN ('HELD', 'CONFIRMED', 'EXPIRED')
- reservation_key — TEXT, NOT NULL, UNIQUE (server-generated secret)
- customer_name - TEXT, NULL until confirmed
- customer_email - TEXT, NULL until confirmed
- confirmation_code - TEXT, UNIQUE, NULL until confirmed
- expires_at - TIMESTAMPTZ, NOT NULL (hold deadline)
- created_at - TIMESTAMPTZ, NOT NULL, default now()
- confirmed_at - TIMESTAMPTZ, NULL until confirmed
- CHECK: status = 'CONFIRMED' -> customer_name, customer_email, confirmation_code NOT NULL

# showtime_seats
- showtime_id - BIGINT, FK -> showtimes
- seat_id - BIGINT, FK -> seats
- status - TEXT, NOT NULL, default 'AVAILABLE', CHECK IN ('AVAILABLE', 'HELD', 'BOOKED')
- booking_id - UUID, FK -> bookings, NULL when AVAILABLE
- held_until - TIMESTAMPTZ, NULL unless HELD
- updated_at - TIMESTAMPTZ, NOT NULL, default now()
- PK(showtime_id, seat_id)
- INDEX on booking_id
- CHECK: AVAILABLE -> booking_id NULL; HELD -> booking_id and held_until NOT NULL; BOOKED -> booking_id NOT NULL

# Status values
- bookings: HELD -> CONFIRMED, or HELD -> EXPIRED or HELD -> RELEASED
- showtime_seats: AVAILABLE -> HELD -> BOOKED, or HELD -> AVAILABLE (expired / released)


# Important facts
- Seat vs Availablity: A seat is a physical location, availability is tied with showtime for each seat
- NO booking: holding a seat is a single conditional UPDATE on showtime_seats
                - Only success if AVAILABLE or HELD-but-expired. 
                - Postgres row locks guarantee only one request wins.
- Hold expiry: keeps the race check to one table.
- Guest checkout/ no users table: customer details stored on bookings at confirmation.
- Postgres as source of truth, Delta for analytics
