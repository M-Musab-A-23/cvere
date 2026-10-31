import { useEffect, useState } from "react";

export default function App() {
  const [health, setHealth] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => setError("Backend not reachable. Is uvicorn running?"));
  }, []);

  return (
    <main className="page">
      <h1>CVere</h1>
      <p className="muted">Evidence-verifying hiring pipeline</p>
      {error && <p className="bad">{error}</p>}
      {health && (
        <ul>
          <li>Backend: {health.status}</li>
          <li>
            Model {health.llm_model}: {health.llm_available ? "available" : "not running"}
          </li>
        </ul>
      )}
    </main>
  );
}
