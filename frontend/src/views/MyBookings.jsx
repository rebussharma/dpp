import { useState } from "react";
import { api } from "../api.js";
import { formatDateTime } from "../format.js";
import { useDelayedFlag, useLatestRequest } from "../hooks.js";
import { ErrorMessage, Spinner } from "./Status.jsx";

// Confirmed bookings for an email (GET /api/bookings?email=).
export default function MyBookings() {
  const request = useLatestRequest();
  const showSpinner = useDelayedFlag(request.pending);
  const [email, setEmail] = useState("");
  const [result, setResult] = useState(null); // { email, bookings } | { error }

  const search = async (event) => {
    event.preventDefault();
    const searched = email.trim();
    const res = await request.run(() => api(`/bookings?email=${encodeURIComponent(searched)}`));
    if (res) setResult(res.error ? { error: res.error } : { email: searched, bookings: res.data });
  };

  return (
    <section>
      <h2>My bookings</h2>
      <form className="form form-inline" onSubmit={search}>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            maxLength={254}
            required
            autoComplete="email"
          />
        </label>
        <button type="submit" className="button primary" disabled={request.pending}>
          Find bookings
        </button>
        {showSpinner && <Spinner />}
      </form>

      {result?.error && <ErrorMessage error={result.error} />}
      {result?.bookings && !result.bookings.length && (
        <p className="muted">No confirmed bookings for {result.email}.</p>
      )}
      {result?.bookings?.length > 0 && (
        <ul className="booking-list">
          {result.bookings.map((b) => (
            <li key={b.confirmation_code} className="panel">
              <div className="panel-header">
                <strong>{b.movie}</strong>
                <span className="code-small">{b.confirmation_code}</span>
              </div>
              <p className="muted">
                {b.theater} · {formatDateTime(b.starts_at)} · Seat{b.seats.length > 1 ? "s" : ""}{" "}
                {b.seats.join(", ")}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
