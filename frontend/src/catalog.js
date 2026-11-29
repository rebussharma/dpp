// Indexes GET /api/catalog once so every browse screen is a lookup, not a request.
export function indexCatalog({ movies, theaters, screens, showtimes }) {
  const theaterById = new Map(theaters.map((t) => [t.theater_id, t]));
  const screenById = new Map(
    screens.map((s) => [s.screen_id, { ...s, theater: theaterById.get(s.theater_id) }]),
  );
  const showtimesByMovie = new Map(movies.map((m) => [m.movie_id, []]));
  for (const st of showtimes) {
    const screen = screenById.get(st.screen_id);
    if (!screen || !showtimesByMovie.has(st.movie_id)) continue;
    showtimesByMovie.get(st.movie_id).push({ ...st, screen });
  }
  return { movies, showtimesByMovie };
}

// Upcoming showtimes for a movie, grouped by theater (name, then city), each group by start time.
export function showtimesByTheater(catalog, movieId, now = Date.now()) {
  const groups = new Map();
  for (const st of catalog.showtimesByMovie.get(movieId) ?? []) {
    // The catalog was loaded once; hide showtimes that have started since.
    if (Date.parse(st.starts_at) <= now) continue;
    const { theater } = st.screen;
    if (!groups.has(theater.theater_id)) groups.set(theater.theater_id, { theater, showtimes: [] });
    groups.get(theater.theater_id).showtimes.push(st);
  }
  const byName = (a, b) =>
    a.theater.name.localeCompare(b.theater.name) || a.theater.city.localeCompare(b.theater.city);
  const byStart = (a, b) =>
    a.starts_at.localeCompare(b.starts_at) || a.screen.name.localeCompare(b.screen.name);
  return [...groups.values()].sort(byName).map((g) => ({ ...g, showtimes: g.showtimes.sort(byStart) }));
}
