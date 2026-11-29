import { useEffect, useState } from "react";
import { formatDateTime } from "../format.js";

const MAX_SEATS = 10;

// The parent owns fetching: `seatMap` is GET /api/showtimes/{id}/seats, and `onRefresh`
// refetches it (Refresh button now; after a 409 on hold once holds exist).
export default function SeatMap({ seatMap, refreshing, onRefresh }) {
  const [selected, setSelected] = useState(() => new Set());

  // After a refresh, drop any selected seat that someone else has taken.
  useEffect(() => {
    const available = new Set(
      seatMap.seats.filter((s) => s.status === "AVAILABLE").map((s) => s.seat_id),
    );
    setSelected((prev) => new Set([...prev].filter((id) => available.has(id))));
  }, [seatMap]);

  const toggle = (seat) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(seat.seat_id)) next.delete(seat.seat_id);
      else if (next.size < MAX_SEATS) next.add(seat.seat_id);
      return next;
    });

  const selectedNumbers = seatMap.seats
    .filter((s) => selected.has(s.seat_id))
    .map((s) => s.seat_number);

  return (
    <section>
      <h2>{seatMap.movie}</h2>
      <p className="muted">
        {seatMap.theater} · {seatMap.screen} · {formatDateTime(seatMap.starts_at)}
      </p>

      <div className="screen" aria-hidden="true">
        <svg viewBox="0 0 300 24" preserveAspectRatio="none">
          <path d="M4 22 Q150 -6 296 22" />
        </svg>
        <span>Screen</span>
      </div>

      <div className="seat-grid" role="group" aria-label="Seats">
        {seatMap.seats.map((seat) => {
          const isSelected = selected.has(seat.seat_id);
          const unavailable = seat.status !== "AVAILABLE";
          const state = unavailable ? "unavailable" : isSelected ? "selected" : "available";
          return (
            <button
              key={seat.seat_id}
              type="button"
              className={`seat seat-${state}`}
              disabled={unavailable}
              aria-pressed={isSelected}
              aria-label={`Seat ${seat.seat_number}, ${state}`}
              onClick={() => toggle(seat)}
            >
              {seat.seat_number}
            </button>
          );
        })}
      </div>

      <ul className="legend" aria-label="Legend">
        <li>
          <span className="swatch seat-available" /> Available
        </li>
        <li>
          <span className="swatch seat-selected" /> Selected
        </li>
        <li>
          <span className="swatch seat-unavailable" /> Unavailable
        </li>
      </ul>

      <div className="selection">
        <p>
          {selectedNumbers.length
            ? `Selected: seat${selectedNumbers.length > 1 ? "s" : ""} ${selectedNumbers.join(", ")}`
            : `Select up to ${MAX_SEATS} seats.`}
        </p>
        <button
          type="button"
          className="button secondary"
          onClick={onRefresh}
          disabled={refreshing}
        >
          Refresh seats
        </button>
      </div>
    </section>
  );
}
