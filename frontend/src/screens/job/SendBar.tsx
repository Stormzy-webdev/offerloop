import { useState } from "react";
import { AFTER_APPLYING, api, type Export, type Job } from "../../api/client";

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

/**
 * The last step: make the PDF, open it, send it yourself, then mark the job applied.
 *
 * Offerloop never sends anything. "Mark applied" keeps a copy of the PDF you
 * sent and sets a follow-up date a week later; Undo puts everything back.
 * What happens after that (status, follow-up) is in TrackingBar, under the job title.
 */
export function SendBar({ job, exported, toReview, onChanged }: {
  job: Job;
  exported: Export | null;
  toReview: number;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState<"" | "pdf" | "applied" | "status">("");
  const [error, setError] = useState("");
  const applied = AFTER_APPLYING.some((s) => s.value === job.status);
  const skipped = job.status === "skipped";

  async function run(kind: "pdf" | "applied" | "status", action: () => Promise<unknown>) {
    setBusy(kind);
    setError("");
    try {
      await action();
      await onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Something went wrong.");
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="sendbar">
      <div className="sendbar-row">
        {!applied && !skipped && (
          <button className={exported ? "" : "primary"} disabled={busy !== ""} onClick={() => run("pdf", () => api.makePdf(job.id))}>
            {busy === "pdf" ? "Making PDF…" : exported ? "Make PDF again" : "Make PDF"}
          </button>
        )}
        {exported && (
          <>
            <a className="sendbar-file" href={api.exportUrl(exported.file)} target="_blank" rel="noreferrer">
              {exported.file}
            </a>
            <span className="muted small">
              {exported.pages} {exported.pages === 1 ? "page" : "pages"} · {shortDate(exported.created_at)}
            </span>
            <button className="quiet" onClick={() => void api.openExportsFolder()}>Show in folder</button>
          </>
        )}
        <span className="sendbar-end">
          {!applied && !skipped && (
            <>
              <button className="quiet" disabled={busy !== ""} onClick={() => run("status", () => api.setStatus(job.id, "skipped"))}>
                Not applying
              </button>
              {exported && (
                <button className="primary" disabled={busy !== ""} onClick={() => run("applied", () => api.markApplied(job.id))}>
                  {busy === "applied" ? "Saving…" : "Mark applied"}
                </button>
              )}
            </>
          )}
        </span>
      </div>

      {!exported && !applied && !skipped && toReview > 0 && (
        <p className="muted small">
          {toReview} {toReview === 1 ? "change is" : "changes are"} still to review. Unreviewed lines go into the PDF in
          your original wording.
        </p>
      )}
      {exported && exported.cut.length > 0 && (
        <details className="sendbar-cut">
          <summary>
            {exported.cut.length} {exported.cut.length === 1 ? "line" : "lines"} left out to fit two pages
          </summary>
          <ul>
            {exported.cut.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </details>
      )}
      {exported && !exported.readability.ok && (
        <div className="notice caution">
          <strong>Check the PDF before sending:</strong>
          <ul>
            {exported.readability.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      {error && <p className="error-text" role="alert">{error}</p>}
    </div>
  );
}
