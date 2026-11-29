import { useCallback, useEffect, useMemo, useState } from "react";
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

// No router: movies -> showtimes (by theater) -> seat map -> hold -> confirmation,
// plus a "My bookings" lookup. The catalog loads once; the seat map is fetched fresh on every
// visit, on Refresh, and after any 409. While a fetch runs the current screen stays up, and a
// spinner appears only after ~300 ms.
export default function App() {
  const catalogRequest = useLatestRequest();
  const [catalog, setCatalog] = useState(null);
  const [catalogError, setCatalogError] = useState(null);

  const seatRequest = useLatestRequest();
  const [seatMap, setSeatMap] = useState(null);
  const [seatError, setSeatError] = useState(null);

  const [view, setView] = useState("browse"); // "browse" | "bookings"
  const [movieId, setMovieId] = useState(null);
  const [showtimeId, setShowtimeId] = useState(null);

  // Booking flow. `busy` names the action in flight; its button and navigation are disabled.
  const [hold, setHold] = useState(null);
  const [confirmation, setConfirmation] = useState(null);
  const [busy, setBusy] = useState(null); // "hold" | "confirm" | "release" | null
  const [notice, setNotice] = useState(null);
  const [actionError, setActionError] = useState(null);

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

  // Fetch the seat map, then switch to it. Also used for Refresh and after every 409.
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

  const goTo = (nextMovieId, nextShowtimeId = null) => {
    abandonHold();
    seatRequest.cancel();
    setSeatError(null);
    clearMessages();
    setConfirmation(null);
    setView("browse");
    setMovieId(nextMovieId);
    setShowtimeId(nextShowtimeId);
    if (nextShowtimeId === null) setSeatMap(null);
  };

  const back = () => {
    if (view === "bookings") setView("browse");
    else if (confirmation) goTo(null);
    else if (showtimeId) goTo(movieId);
    else goTo(null);
  };

  const showBookings = () => {
    goTo(null);
    setView("bookings");
  };

  const handleConflict = (error) => {
    setHold(null);
    setNotice(CONFLICT_MESSAGES[error.code] ?? error.message);
    openSeatMap(showtimeId);
  };

  const holdSeats = async (seatIds) => {
    clearMessages();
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
      openSeatMap(showtimeId);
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
    openSeatMap(showtimeId);
  };

  const pending = catalogRequest.pending || seatRequest.pending;
  const showSpinner = useDelayedFlag(pending);
  const navLocked = busy !== null;

  let content;
  if (view === "bookings") {
    content = <MyBookings />;
  } else if (confirmation) {
    content = <Confirmation confirmation={confirmation} onDone={() => goTo(null)} />;
  } else if (!index) {
    content = catalogError ? <ErrorMessage error={catalogError} onRetry={loadCatalog} /> : null;
  } else if (showtimeId && seatMap) {
    content = (
      <>
        <SeatMap
          key={showtimeId}
          seatMap={seatMap}
          heldSeatIds={hold?.seat_ids ?? null}
          refreshing={seatRequest.pending}
          holding={busy === "hold"}
          onRefresh={() => openSeatMap(showtimeId)}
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
      </>
    );
  } else if (movie) {
    content = <ShowtimeList catalog={index} movie={movie} onSelect={openSeatMap} />;
  } else {
    content = <MovieList movies={index.movies} onSelect={(m) => goTo(m.movie_id)} />;
  }

  const canGoBack = view === "bookings" || confirmation || movie;

  return (
    <main className="page" aria-busy={pending || navLocked}>
      <header className="header">
        <h1>
          <button type="button" className="link" onClick={() => goTo(null)} disabled={navLocked}>
            Movie Seat Booking
          </button>
        </h1>
        <div className="header-actions">
          {showSpinner && <Spinner />}
          {view !== "bookings" && (
            <button type="button" className="link nav-link" onClick={showBookings} disabled={navLocked}>
              My bookings
            </button>
          )}
          {canGoBack && (
            <button type="button" className="button secondary" onClick={back} disabled={navLocked}>
              ← Back
            </button>
          )}
        </div>
      </header>

      {notice && <Notice>{notice}</Notice>}
      {seatError && <ErrorMessage error={seatError} />}
      {actionError && <ErrorMessage error={actionError} />}
      {content}
    </main>
  );
}
