import { useEffect, useState } from "react";
import { api, type Health } from "./api/client";

type Status = { kind: "loading" } | { kind: "ok"; health: Health } | { kind: "error"; message: string };

/** Placeholder home screen for step 1a: proves the frontend can reach the backend. */
export function App() {
  const [status, setStatus] = useState<Status>({ kind: "loading" });

  useEffect(() => {
    api
      .health()
      .then((health) => setStatus({ kind: "ok", health }))
      .catch((error: unknown) =>
        setStatus({ kind: "error", message: error instanceof Error ? error.message : String(error) }),
      );
  }, []);

  return (
    <main style={{ padding: "var(--space-8)", maxWidth: 720 }}>
      <h1 style={{ fontSize: "var(--text-xl)", margin: 0 }}>Offerloop</h1>
      <p style={{ color: "var(--text-muted)" }} role="status">
        {status.kind === "loading" && "Connecting to the backend…"}
        {status.kind === "ok" && `Backend OK · version ${status.health.version}`}
        {status.kind === "error" && `Backend not reachable: ${status.message}`}
      </p>
    </main>
  );
}
