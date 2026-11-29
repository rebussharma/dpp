import { posterFor } from "../posters.js";

export default function MovieList({ movies, selectedId, disabled, onSelect }) {
  if (!movies.length) return <p className="muted">No movies yet.</p>;

  return (
    <ul className="card-grid">
      {movies.map((movie) => {
        const poster = posterFor(movie.title);
        const selected = movie.movie_id === selectedId;
        return (
          <li key={movie.movie_id}>
            <button
              type="button"
              className={`card movie-card${selected ? " is-selected" : ""}`}
              aria-pressed={selected}
              disabled={disabled}
              onClick={() => onSelect(movie)}
            >
              {poster ? (
                <img className="poster" src={poster} alt="" />
              ) : (
                <span className="poster poster-missing" aria-hidden="true">
                  {movie.title.charAt(0)}
                </span>
              )}
              <span className="card-title">{movie.title}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
