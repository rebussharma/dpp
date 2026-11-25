# API
Base path: '/api'
res/response: json
time: UTC

## Endpoints
GET - /api/health | Database health check (conneciton etc)
GET - /api/movies | List movies
GET - /api/showtimes?movie_id=&date= | Showtimes for a movie, grouped by theater 
GET - /api/showtimes/{showtime_id}/seats | Seat map with per-seat status 
POST -  /api/holds | Hold 1–10 seats (creates HELD booking) 
DELETE - /api/holds/{booking_id} | Release a hold 
POST - /api/bookings/{booking_id}/confirm | Confirm a hold with customer details 

# Error
{"error": "CODE", "message":"human-readable"}

# API notes
- All or nothing: If seat is not available, roll back, return 409
- Concurrency: the hold is a single conditional UPDATE on showtime_seats; Postgres row locks ensure one winner per seat.
- Expiry is lazy: Expired holds are treated as AVAILABLE by reads and can be re-taken by the hold UPDATE; no background job required (optional cleanup job could mark bookings EXPIRED).
