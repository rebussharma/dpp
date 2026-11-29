import { showtimesByTheater } from "../catalog.js";
import { formatDate, formatTime } from "../format.js";

export default function ShowtimeList({ catalog, movie, onSelect }) {
  const groups = showtimesByTheater(catalog, movie.movie_id);

  return (
    <section>
      <h2>{movie.title}</h2>
      {!groups.length && <p className="muted">No upcoming showtimes.</p>}
      {groups.map(({ theater, showtimes }) => (
        <div key={theater.theater_id} className="theater">
          <h3>
            {theater.name} <span className="muted">· {theater.city}</span>
          </h3>
          <ul className="showtimes">
            {showtimes.map((st) => (
              <li key={st.showtime_id}>
                <button
                  type="button"
                  className="showtime"
                  onClick={() => onSelect(st.showtime_id)}
                >
                  <span>{formatDate(st.starts_at)}</span>
                  <strong>{formatTime(st.starts_at)}</strong>
                  <span className="muted">{st.screen.name}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}
