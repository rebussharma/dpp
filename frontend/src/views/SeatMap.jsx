import { useEffect, useState } from "react";
import { formatDateTime } from "../format.js";

const MAX_SEATS = 10;

function holdLabel(count, holding) {
  if (holding) return "Holding…";
  if (!count) return "Hold seats";
  return `Hold ${count} seat${count === 1 ? "" : "s"}`;
}

// The parent owns fetching and the hold: `seatMap` is GET /api/showtimes/{id}/seats,
// `onRefresh` refetches it, `onHold(seatIds)` places the hold. While a hold is active
// (`heldSeatIds`), those seats show as yours and the map is locked.
export default function SeatMap({ seatMap, heldSeatIds, refreshing, holding, onRefresh, onHold }) {
  const [selected, setSelected] = useState(() => new Set());
  const held = heldSeatIds ? new Set(heldSeatIds) : null;

  // After a refresh, drop any selected seat that someone else has taken.
  useEffect(() => {
    const available = new Set(
      seatMap.seats.filter((s) => s.status === "AVAILABLE").map((s) => s.seat_id),
    );
    setSelected((prev) => new Set([...prev].filter((id) => available.has(id))));
  }, [seatMap]);

  // A placed hold replaces the selection; after it ends, start from an empty selection.
  useEffect(() => {
    setSelected(new Set());
  }, [heldSeatIds]);

  const toggle = (seat) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(seat.seat_id)) next.delete(seat.seat_id);
      else if (next.size < MAX_SEATS) next.add(seat.seat_id);
      return next;
    });

  const seatState = (seat) => {
    if (held) return held.has(seat.seat_id) ? "yours" : "unavailable";
    if (seat.status !== "AVAILABLE") return "unavailable";
    return selected.has(seat.seat_id) ? "selected" : "available";
  };

  const selectedSeats = seatMap.seats.filter((s) => selected.has(s.seat_id));
  const selectedNumbers = selectedSeats.map((s) => s.seat_number);
  const locked = held !== null || holding;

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
          const state = seatState(seat);
          return (
            <button
              key={seat.seat_id}
              type="button"
              className={`seat seat-${state === "yours" ? "selected" : state}`}
              disabled={locked || state === "unavailable"}
              aria-pressed={state === "selected" || state === "yours"}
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
          <span className="swatch seat-selected" /> {held ? "Your hold" : "Selected"}
        </li>
        <li>
          <span className="swatch seat-unavailable" /> Unavailable
        </li>
      </ul>

      {!held && (
        <div className="selection">
          <p>
            {selectedNumbers.length
              ? `Selected: seat${selectedNumbers.length > 1 ? "s" : ""} ${selectedNumbers.join(", ")}`
              : `Select up to ${MAX_SEATS} seats.`}
          </p>
          <div className="actions">
            <button
              type="button"
              className="button secondary"
              onClick={onRefresh}
              disabled={refreshing || holding}
            >
              Refresh seats
            </button>
            <button
              type="button"
              className="button primary"
              onClick={() => onHold(selectedSeats.map((s) => s.seat_id))}
              disabled={!selectedSeats.length || holding || refreshing}
            >
              {holdLabel(selectedSeats.length, holding)}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
