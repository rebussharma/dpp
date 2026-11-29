import { showtimesByTheater } from "../catalog.js";
import { formatDate, formatTime } from "../format.js";

export default function ShowtimeList({ catalog, movie, selectedId, disabled, onSelect }) {
  const groups = showtimesByTheater(catalog, movie.movie_id);

  if (!groups.length) return <p className="muted">No upcoming showtimes.</p>;

  return groups.map(({ theater, showtimes }) => (
    <div key={theater.theater_id} className="theater">
      <h3>
        {theater.name} <span className="muted">· {theater.city}</span>
      </h3>
      <ul className="showtimes">
        {showtimes.map((st) => {
          const selected = st.showtime_id === selectedId;
          return (
            <li key={st.showtime_id}>
              <button
                type="button"
                className={`showtime${selected ? " is-selected" : ""}`}
                aria-pressed={selected}
                disabled={disabled}
                onClick={() => onSelect(st.showtime_id)}
              >
                <span>{formatDate(st.starts_at)}</span>
                <strong>{formatTime(st.starts_at)}</strong>
                <span className="muted">{st.screen.name}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  ));
}
