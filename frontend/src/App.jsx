import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api.js";
import { indexCatalog } from "./catalog.js";
import { useDelayedFlag, useLatestRequest } from "./hooks.js";
import MovieList from "./views/MovieList.jsx";
import SeatMap from "./views/SeatMap.jsx";
import ShowtimeList from "./views/ShowtimeList.jsx";
import { ErrorMessage, Spinner } from "./views/Status.jsx";

// No router: movies -> showtimes (by theater) -> seat map.
// The catalog loads once; only the seat map is fetched, fresh on every visit and refresh.
// While a fetch runs, the current screen stays up; a spinner appears only after ~300 ms.
export default function App() {
  const catalogRequest = useLatestRequest();
  const [catalog, setCatalog] = useState(null);
  const [catalogError, setCatalogError] = useState(null);

  const seatRequest = useLatestRequest();
  const [seatMap, setSeatMap] = useState(null);
  const [seatError, setSeatError] = useState(null);

  const [movieId, setMovieId] = useState(null);
  const [showtimeId, setShowtimeId] = useState(null);

  const loadCatalog = useCallback(async () => {
    setCatalogError(null);
    const result = await catalogRequest.run(() => api("/catalog"));
    if (!result) return;
    if (result.error) setCatalogError(result.error);
    else setCatalog(result.data);
  }, [catalogRequest.run]);

  useEffect(() => {
    loadCatalog();
  }, [loadCatalog]);

  const index = useMemo(() => catalog && indexCatalog(catalog), [catalog]);
  const movie = index?.movies.find((m) => m.movie_id === movieId) ?? null;

  // Fetch the seat map, then switch to it. Also used for Refresh and, later, after a 409.
  const openSeatMap = useCallback(
    async (id) => {
      setSeatError(null);
      const result = await seatRequest.run(() => api(`/showtimes/${id}/seats`));
      if (!result) return;
      if (result.error) {
        setSeatError(result.error);
        return;
      }
      setSeatMap(result.data);
      setShowtimeId(id);
    },
    [seatRequest.run],
  );

  const goTo = (nextMovieId, nextShowtimeId = null) => {
    seatRequest.cancel();
    setSeatError(null);
    setMovieId(nextMovieId);
    setShowtimeId(nextShowtimeId);
    if (nextShowtimeId === null) setSeatMap(null);
  };
  const back = () => (showtimeId ? goTo(movieId) : goTo(null));

  const pending = catalogRequest.pending || seatRequest.pending;
  const showSpinner = useDelayedFlag(pending);

  let content;
  if (!index) {
    content = catalogError ? <ErrorMessage error={catalogError} onRetry={loadCatalog} /> : null;
  } else if (showtimeId && seatMap) {
    content = (
      <SeatMap
        key={showtimeId}
        seatMap={seatMap}
        refreshing={seatRequest.pending}
        onRefresh={() => openSeatMap(showtimeId)}
      />
    );
  } else if (movie) {
    content = <ShowtimeList catalog={index} movie={movie} onSelect={openSeatMap} />;
  } else {
    content = <MovieList movies={index.movies} onSelect={(m) => goTo(m.movie_id)} />;
  }

  return (
    <main className="page" aria-busy={pending}>
      <header className="header">
        <h1>
          <button type="button" className="link" onClick={() => goTo(null)}>
            Movie Seat Booking
          </button>
        </h1>
        <div className="header-actions">
          {showSpinner && <Spinner />}
          {movie && (
            <button type="button" className="button secondary" onClick={back}>
              ← Back
            </button>
          )}
        </div>
      </header>

      {seatError && <ErrorMessage error={seatError} />}
      {content}
    </main>
  );
}
