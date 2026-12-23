import { useState } from "react";
import { api } from "../../api/client";

/**
 * Delete a job you never applied for. Asks once, inline, before doing it.
 * (The backend refuses jobs you applied for: they stay in your history.)
 */
export function DeleteJob({ jobId, label = "Delete", className = "quiet", onDeleted }: { jobId: number; label?: string; className?: string; onDeleted: () => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");

  async function remove() {
    try {
      await api.deleteJob(jobId);
      onDeleted();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't delete it.");
      setAsking(false);
    }
  }

  if (!asking) {
    return (
      <>
        <button className={className} onClick={() => setAsking(true)}>{label}</button>
        {error && <span className="error-text small" role="alert">{error}</span>}
      </>
    );
  }
  return (
    <span className="delete-confirm" role="alertdialog" aria-label="Confirm delete">
      <span className="small">Delete this job and its analysis?</span>
      <button className="override" onClick={() => void remove()} autoFocus>Delete</button>
      <button className="quiet" onClick={() => setAsking(false)}>Cancel</button>
    </span>
  );
}
