import { useEffect, useState } from "react";

// Time left on the hold, measured against the server's clock (offset taken when the hold was made).
function useRemainingMs(expiresAt, clockOffsetMs) {
  const [ms, setMs] = useState(() => Date.parse(expiresAt) - (Date.now() + clockOffsetMs));
  useEffect(() => {
    const tick = () => setMs(Date.parse(expiresAt) - (Date.now() + clockOffsetMs));
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [expiresAt, clockOffsetMs]);
  return Math.max(0, ms);
}

function formatCountdown(ms) {
  const total = Math.ceil(ms / 1000);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

// Shown while a hold is active: countdown, guest details, Confirm and Release.
// `busy` is the action in flight; every button is disabled until it finishes.
export default function HoldPanel({ hold, seatMap, busy, onConfirm, onRelease, onExpired }) {
  const [customerName, setCustomerName] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");
  const remainingMs = useRemainingMs(hold.expires_at, hold.clockOffsetMs);
  const expired = remainingMs === 0;

  const seatNumbers = seatMap.seats
    .filter((s) => hold.seat_ids.includes(s.seat_id))
    .map((s) => s.seat_number);

  if (expired) {
    return (
      <section className="panel">
        <h3>Your hold expired</h3>
        <p className="muted">
          {seatNumbers.length > 1 ? "Seats" : "Seat"} {seatNumbers.join(", ")}{" "}
          {seatNumbers.length > 1 ? "are" : "is"} no longer reserved for you.
        </p>
        <button type="button" className="button primary" onClick={onExpired}>
          Choose seats again
        </button>
      </section>
    );
  }

  const submit = (event) => {
    event.preventDefault();
    onConfirm({ customerName, customerEmail });
  };

  return (
    <section className="panel" aria-label="Your hold">
      <div className="panel-header">
        <h3>
          Seat{seatNumbers.length > 1 ? "s" : ""} {seatNumbers.join(", ")} held for you
        </h3>
        <span className={`countdown${remainingMs < 60_000 ? " countdown-low" : ""}`}>
          {formatCountdown(remainingMs)}
        </span>
      </div>

      <form className="form" onSubmit={submit}>
        <label>
          Name
          <input
            value={customerName}
            onChange={(e) => setCustomerName(e.target.value)}
            maxLength={200}
            required
            disabled={busy !== null}
            autoComplete="name"
          />
        </label>
        <label>
          Email
          <input
            type="email"
            value={customerEmail}
            onChange={(e) => setCustomerEmail(e.target.value)}
            maxLength={254}
            required
            disabled={busy !== null}
            autoComplete="email"
          />
        </label>
        <div className="actions">
          <button
            type="button"
            className="button secondary"
            onClick={onRelease}
            disabled={busy !== null}
          >
            {busy === "release" ? "Releasing…" : "Release"}
          </button>
          <button type="submit" className="button primary" disabled={busy !== null}>
            {busy === "confirm" ? "Confirming…" : "Confirm booking"}
          </button>
        </div>
      </form>
    </section>
  );
}
