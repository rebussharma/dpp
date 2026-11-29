export function Spinner() {
  return <span className="spinner" role="status" aria-label="Loading" />;
}

export function Notice({ children }) {
  return (
    <div className="notice" role="status">
      {children}
    </div>
  );
}

export function ErrorMessage({ error, onRetry }) {
  return (
    <div className="error" role="alert">
      <p>{error.message || "Something went wrong."}</p>
      {onRetry && (
        <button type="button" className="button secondary" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}
