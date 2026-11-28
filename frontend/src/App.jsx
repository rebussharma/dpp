import { useEffect, useState } from "react";
import { api } from "./api.js";

export default function App() {
  const [health, setHealth] = useState("checking");

  useEffect(() => {
    api("/health")
      .then(() => setHealth("ok"))
      .catch((err) => setHealth(`unavailable (${err.code})`));
  }, []);

  return (
    <main className="page">
      <h1>Movie Seat Booking</h1>
      <p className="muted">Database: {health}</p>
    </main>
  );
}
