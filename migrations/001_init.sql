-- 001_init: all 7 tables. Source of truth: docs/data-model.md.
-- Run once, as the table owner. Never edit after it has been applied.
\set ON_ERROR_STOP on

BEGIN;

SET LOCAL search_path = public;

CREATE TABLE movies (
    movie_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title    TEXT NOT NULL,
    CONSTRAINT movies_title_key UNIQUE (title)
);

CREATE TABLE theaters (
    theater_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL,
    city       TEXT NOT NULL,
    CONSTRAINT theaters_name_city_key UNIQUE (name, city)
);

CREATE TABLE screens (
    screen_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    theater_id BIGINT NOT NULL REFERENCES theaters,
    name       TEXT NOT NULL,
    CONSTRAINT screens_theater_id_name_key UNIQUE (theater_id, name)
);

CREATE TABLE seats (
    seat_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    screen_id   BIGINT NOT NULL REFERENCES screens,
    seat_number INT NOT NULL,
    CONSTRAINT seats_screen_id_seat_number_key UNIQUE (screen_id, seat_number),
    CONSTRAINT seats_seat_number_check CHECK (seat_number BETWEEN 1 AND 10)
);

CREATE TABLE showtimes (
    showtime_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    movie_id    BIGINT NOT NULL REFERENCES movies,
    screen_id   BIGINT NOT NULL REFERENCES screens,
    starts_at   TIMESTAMPTZ NOT NULL,
    CONSTRAINT showtimes_screen_id_starts_at_key UNIQUE (screen_id, starts_at)
);

-- An expired hold is derived on read (status = 'HELD' AND expires_at <= now()), never stored.
CREATE TABLE bookings (
    booking_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    showtime_id       BIGINT NOT NULL REFERENCES showtimes,
    status            TEXT NOT NULL,
    reservation_key   TEXT NOT NULL,
    customer_name     TEXT,
    customer_email    TEXT,
    confirmation_code TEXT,
    expires_at        TIMESTAMPTZ NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    confirmed_at      TIMESTAMPTZ,
    seat_count        INT NOT NULL,
    CONSTRAINT bookings_reservation_key_key UNIQUE (reservation_key),
    CONSTRAINT bookings_confirmation_code_key UNIQUE (confirmation_code),
    CONSTRAINT bookings_status_check CHECK (status IN ('HELD', 'CONFIRMED', 'RELEASED')),
    CONSTRAINT bookings_seat_count_check CHECK (seat_count BETWEEN 1 AND 10),
    CONSTRAINT bookings_confirmed_fields_check CHECK (
        status <> 'CONFIRMED'
        OR (
            customer_name IS NOT NULL
            AND customer_email IS NOT NULL
            AND confirmation_code IS NOT NULL
            AND confirmed_at IS NOT NULL
        )
    )
);

CREATE TABLE showtime_seats (
    showtime_id BIGINT NOT NULL REFERENCES showtimes,
    seat_id     BIGINT NOT NULL REFERENCES seats,
    status      TEXT NOT NULL DEFAULT 'AVAILABLE',
    booking_id  UUID REFERENCES bookings,
    held_until  TIMESTAMPTZ,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (showtime_id, seat_id),
    CONSTRAINT showtime_seats_status_check CHECK (status IN ('AVAILABLE', 'HELD', 'BOOKED')),
    -- held_until must be NULL unless HELD, so a BOOKED seat can never look like an expired hold.
    CONSTRAINT showtime_seats_state_check CHECK (
        (status = 'AVAILABLE' AND booking_id IS NULL AND held_until IS NULL)
        OR (status = 'HELD' AND booking_id IS NOT NULL AND held_until IS NOT NULL)
        OR (status = 'BOOKED' AND booking_id IS NOT NULL AND held_until IS NULL)
    )
);

CREATE INDEX showtime_seats_booking_id_idx ON showtime_seats (booking_id);

COMMIT;
