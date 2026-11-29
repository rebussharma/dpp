import { formatDateTime } from "../format.js";

export default function Confirmation({ confirmation, onDone }) {
  const { confirmation_code: code, seatMap, seatNumbers, customerEmail } = confirmation;
  return (
    <section className="panel confirmation">
      <h2>Booking confirmed</h2>
      <p className="muted">Confirmation code</p>
      <p className="code">{code}</p>
      <dl className="details">
        <dt>Movie</dt>
        <dd>{seatMap.movie}</dd>
        <dt>Where</dt>
        <dd>
          {seatMap.theater} · {seatMap.screen}
        </dd>
        <dt>When</dt>
        <dd>{formatDateTime(seatMap.starts_at)}</dd>
        <dt>Seats</dt>
        <dd>{seatNumbers.join(", ")}</dd>
      </dl>
      <p className="muted">Look it up later under “My bookings” with {customerEmail}.</p>
      <button type="button" className="button primary" onClick={onDone}>
        Book more seats
      </button>
    </section>
  );
}
