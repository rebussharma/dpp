# Architecture

## Overview
A databricks app serves the UI and API for a movie ticker booking applicaiton.
Lakebase postgres is the transactional source of truth and a scheduled lakeflow job takes snapshot into
the delta lake for analytics.
Unity Catalog governs the Delta tables and the registered Lakebase catalog; the app's own database access uses Postgres roles.
Everything is deployed with Databricks Asset Bundles.

## Diagram
![alt text](architecture.png)

## Components

| Component | Databricks service | Why |
|---|---|---|
| UI + API | Databricks Apps | Hosted, serverless, built-in OAuth, service principal for DB access |
| Transactional store | Lakebase Postgres | Row-level locking + constraints for seat contention; low-latency reads |
| Governance | Unity Catalog | Lakebase DB registered as a catalog; Delta tables governed alongside |
| Analytics pipeline | Lakeflow Jobs | Scheduled snapshot -> medallion layers |
| Analytical store | Delta Lake | Cheap large scans/aggregations, isolated from the app's DB |
| Dashboard (stretch) | AI/BI dashboard | Occupancy by showtime/theater |
| Deployment | Databricks Asset Bundles | App, job, and config as code |

## Booking flow
1. User browses movies -> showtimes -> seat map (reads from Lakebase).
2. Selects seats -> `POST /api/holds` -> one transaction: create HELD booking + conditional UPDATE on showtime_seats. All seats or none.
3. Enters name/email -> `POST /api/bookings/{id}/confirm` -> booking CONFIRMED, seats BOOKED, confirmation code returned.
4. Unconfirmed holds expire after 15 min and become available again.

## Why Postgres as source of truth 
Delta is optimized for analytics; its optimistic concurrency works at the file/table level, not per row,
so it's the wrong tool for many users contending for the same seat. Lakebase gives row locks,
constraints, and foreign keys. Delta gets the data downstream for analytics, where it shines.