-- Grants for the app's service principal. Run as the table owner, after the migrations and after
-- the app exists (adding the Lakebase resource to the app creates its Postgres role).
-- app_role is the service principal's client ID. Safe to re-run.
--   psql -v app_role=<client-id> -f scripts/grants.sql
\set ON_ERROR_STOP on

\if :{?app_role}
\else
    \warn 'app_role is required: -v app_role=<service principal client id>'
    -- \q exits 0, so fail with an error instead.
    DO $$ BEGIN RAISE EXCEPTION 'app_role not set'; END $$;
\endif

BEGIN;

GRANT USAGE ON SCHEMA public TO :"app_role";

GRANT SELECT ON
    public.movies,
    public.theaters,
    public.screens,
    public.seats,
    public.showtimes
TO :"app_role";

GRANT SELECT, INSERT, UPDATE ON
    public.bookings,
    public.showtime_seats
TO :"app_role";

COMMIT;
