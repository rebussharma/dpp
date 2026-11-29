export default function MovieList({ movies, onSelect }) {
  if (!movies.length) return <p className="muted">No movies yet.</p>;

  return (
    <section>
      <h2>Movies</h2>
      <ul className="card-grid">
        {movies.map((movie) => (
          <li key={movie.movie_id}>
            <button type="button" className="card" onClick={() => onSelect(movie)}>
              <span className="card-title">{movie.title}</span>
              <span className="muted">See showtimes →</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
