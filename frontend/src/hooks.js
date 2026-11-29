import { useCallback, useEffect, useRef, useState } from "react";

// True only once `active` has stayed true for `delayMs`, so fast requests never flash a spinner.
export function useDelayedFlag(active, delayMs = 300) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!active) {
      setShown(false);
      return undefined;
    }
    const timer = setTimeout(() => setShown(true), delayMs);
    return () => clearTimeout(timer);
  }, [active, delayMs]);
  return shown;
}

// Runs one request at a time; only the latest one's result counts. `cancel()` drops the
// in-flight one (e.g. the user navigated away). `run` resolves to { data } or { error },
// or null if the request was superseded or cancelled.
export function useLatestRequest() {
  const seq = useRef(0);
  const [pending, setPending] = useState(false);

  const run = useCallback(async (request) => {
    const id = ++seq.current;
    setPending(true);
    let result;
    try {
      result = { data: await request() };
    } catch (error) {
      result = { error };
    }
    if (id !== seq.current) return null;
    setPending(false);
    return result;
  }, []);

  const cancel = useCallback(() => {
    seq.current += 1;
    setPending(false);
  }, []);

  return { pending, run, cancel };
}
