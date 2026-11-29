import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api.js";
import { indexCatalog } from "./catalog.js";
import { useDelayedFlag, useLatestRequest } from "./hooks.js";
import Confirmation from "./views/Confirmation.jsx";
import HoldPanel from "./views/HoldPanel.jsx";
import MovieList from "./views/MovieList.jsx";
import MyBookings from "./views/MyBookings.jsx";
import SeatMap from "./views/SeatMap.jsx";
import ShowtimeList from "./views/ShowtimeList.jsx";
import { ErrorMessage, Notice, Spinner } from "./views/Status.jsx";

// What a 409 means to the user. The seat map is refetched after each one.
const CONFLICT_MESSAGES = {
  SEAT_UNAVAILABLE: "Some of those seats were just taken. The seat map is updated; pick again.",
  HOLD_EXPIRED: "Your hold expired before it was confirmed. The seats may have been taken.",
  INVALID_STATE: "This hold is no longer active.",
};

const scrollTo = (ref) => ref.current?.scrollIntoView({ behavior: "smooth", block: "start" });

// One page, no router. Sections open below each other as you choose:
// movies -> showtimes (by theater) -> seat map with hold/confirm, and "My bookings" at the end.
// The catalog loads once; the seat map is fetched fresh for every showtime, on Refresh, and
// after any 409. While a fetch runs the page stays as it is; a spinner appears only after ~300 ms.
export default function App() {
  const catalogRequest = useLatestRequest();
  const [catalog, setCatalog] = useState(null);
  const [catalogError, setCatalogError] = useState(null);

  const seatRequest = useLatestRequest();
  const [seatMap, setSeatMap] = useState(null);
  const [seatError, setSeatError] = useState(null);

  const [movieId, setMovieId] = useState(null);
  const [showtimeId, setShowtimeId] = useState(null);

  // Booking flow. `busy` names the action in flight; its button and navigation are disabled.
  const [hold, setHold] = useState(null);
  const [confirmation, setConfirmation] = useState(null);
  const [busy, setBusy] = useState(null); // "hold" | "confirm" | "release" | null
  const [notice, setNotice] = useState(null);
  const [actionError, setActionError] = useState(null);

  const showtimesRef = useRef(null);
  const seatsRef = useRef(null);
  const bookingsRef = useRef(null);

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

  // Bring each newly opened section into view.
  useEffect(() => {
    if (movieId) scrollTo(showtimesRef);
  }, [movieId]);
  useEffect(() => {
    if (showtimeId) scrollTo(seatsRef);
  }, [showtimeId]);

  const clearMessages = () => {
    setNotice(null);
    setActionError(null);
  };

  // A hold nobody will confirm: free it now instead of letting it sit until it expires.
  const abandonHold = () => {
    if (!hold) return;
    api(`/holds/${hold.booking_id}`, {
      method: "DELETE",
      headers: { "X-Reservation-Key": hold.reservation_key },
    }).catch(() => {}); // best effort; it expires anyway
    setHold(null);
  };

  const leaveShowtime = () => {
    abandonHold();
    seatRequest.cancel();
    setSeatError(null);
    clearMessages();
    setConfirmation(null);
    setShowtimeId(null);
    setSeatMap(null);
  };

  const selectMovie = (m) => {
    if (m.movie_id === movieId) return scrollTo(showtimesRef);
    leaveShowtime();
    setMovieId(m.movie_id);
  };

  // Fetch the seat map, then show it. Also used for Refresh and after every 409.
  const loadSeatMap = useCallback(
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

  const selectShowtime = (id) => {
    if (id === showtimeId) return scrollTo(seatsRef);
    abandonHold();
    clearMessages();
    setConfirmation(null);
    loadSeatMap(id);
  };

  // Back steps up one level: seat map -> showtimes -> movies.
  const back = () => {
    if (showtimeId) {
      leaveShowtime();
      scrollTo(showtimesRef);
    } else {
      setMovieId(null);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  const handleConflict = (error) => {
    setHold(null);
    setNotice(CONFLICT_MESSAGES[error.code] ?? error.message);
    loadSeatMap(showtimeId);
  };

  const holdSeats = async (seatIds) => {
    clearMessages();
    setConfirmation(null);
    setBusy("hold");
    try {
      const result = await api("/holds", {
        method: "POST",
        body: { showtime_id: showtimeId, seat_ids: seatIds },
      });
      // Count down against the server's clock, not the browser's.
      setHold({ ...result, clockOffsetMs: Date.parse(result.server_now) - Date.now() });
    } catch (error) {
      if (error.status === 409) handleConflict(error);
      else setActionError(error);
    } finally {
      setBusy(null);
    }
  };

  const confirmHold = async ({ customerName, customerEmail }) => {
    clearMessages();
    setBusy("confirm");
    try {
      const result = await api(`/bookings/${hold.booking_id}/confirm`, {
        method: "POST",
        headers: { "X-Reservation-Key": hold.reservation_key },
        body: { customer_name: customerName, customer_email: customerEmail },
      });
      const seatNumbers = seatMap.seats
        .filter((s) => result.seat_ids.includes(s.seat_id))
        .map((s) => s.seat_number);
      setHold(null);
      setConfirmation({ ...result, seatMap, seatNumbers, customerEmail });
      loadSeatMap(showtimeId); // show the newly booked seats as taken
    } catch (error) {
      if (error.status === 409) handleConflict(error);
      else setActionError(error);
    } finally {
      setBusy(null);
    }
  };

  const releaseHold = async () => {
    clearMessages();
    setBusy("release");
    try {
      await api(`/holds/${hold.booking_id}`, {
        method: "DELETE",
        headers: { "X-Reservation-Key": hold.reservation_key },
      });
      setHold(null);
      loadSeatMap(showtimeId);
    } catch (error) {
      if (error.status === 409) handleConflict(error);
      else setActionError(error);
    } finally {
      setBusy(null);
    }
  };

  const holdExpired = () => {
    setHold(null);
    clearMessages();
    loadSeatMap(showtimeId);
  };

  const pending = catalogRequest.pending || seatRequest.pending;
  const showSpinner = useDelayedFlag(pending);
  const navLocked = busy !== null;

  return (
    <main className="page" aria-busy={pending || navLocked}>
      <header className="header">
        <div className="header-start">
          {movie && (
            <button type="button" className="button secondary" onClick={back} disabled={navLocked}>
              ← Back
            </button>
          )}
          <h1>Movie Seat Booking</h1>
        </div>
        <div className="header-actions">
          {showSpinner && <Spinner />}
          <button type="button" className="link nav-link" onClick={() => scrollTo(bookingsRef)}>
            My bookings
          </button>
        </div>
      </header>

      <section className="step">
        <h2>Movies</h2>
        {catalogError && <ErrorMessage error={catalogError} onRetry={loadCatalog} />}
        {index && (
          <MovieList
            movies={index.movies}
            selectedId={movieId}
            disabled={navLocked}
            onSelect={selectMovie}
          />
        )}
      </section>

      {movie && (
        <section className="step" ref={showtimesRef}>
          <h2>Showtimes · {movie.title}</h2>
          {seatError && <ErrorMessage error={seatError} />}
          <ShowtimeList
            catalog={index}
            movie={movie}
            selectedId={showtimeId}
            disabled={navLocked}
            onSelect={selectShowtime}
          />
        </section>
      )}

      {showtimeId && seatMap && (
        <section className="step" ref={seatsRef}>
          <h2>Seats</h2>
          {notice && <Notice>{notice}</Notice>}
          {actionError && <ErrorMessage error={actionError} />}
          <SeatMap
            key={showtimeId}
            seatMap={seatMap}
            heldSeatIds={hold?.seat_ids ?? null}
            refreshing={seatRequest.pending}
            holding={busy === "hold"}
            onRefresh={() => loadSeatMap(showtimeId)}
            onHold={holdSeats}
          />
          {hold && (
            <HoldPanel
              hold={hold}
              seatMap={seatMap}
              busy={busy}
              onConfirm={confirmHold}
              onRelease={releaseHold}
              onExpired={holdExpired}
            />
          )}
          {confirmation && (
            <Confirmation confirmation={confirmation} onDone={() => setConfirmation(null)} />
          )}
        </section>
      )}

      <section className="step" ref={bookingsRef}>
        <MyBookings />
      </section>
    </main>
  );
}
