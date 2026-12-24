import { useState } from "react";
import { AFTER_APPLYING, api, type Job, type JobStatus } from "../../api/client";
import { followUpMessage } from "./followUp";

/** Today as YYYY-MM-DD in local time, to compare with follow_up_on. */
function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

/**
 * Under the job title, once you've decided: when you applied, what happened
 * since (reply, interview, ...), and the follow-up reminder. Shown for every
 * job that isn't "to do", analysed or not.
 */
export function TrackingBar({ job, onChanged }: { job: Job; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
      await onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  if (job.status === "saved") return null;

  if (job.status === "skipped" || job.status === "expired") {
    return (
      <div className="tracking">
        <span className="tracking-note">{job.status === "expired" ? "This advert closed before you applied." : "You decided not to apply."}</span>
        <button className="quiet" disabled={busy} onClick={() => run(() => api.setStatus(job.id, "saved"))}>
          Move back to To do
        </button>
        {error && <span className="error-text" role="alert">{error}</span>}
      </div>
    );
  }

  const followUpDue = job.status === "applied" && !job.silence_until && job.follow_up_on !== null && job.follow_up_on <= localToday();
  return (
    <div className={`tracking${followUpDue ? " due" : ""}`}>
      <span className="tracking-note">
        Applied {job.applied_at ? shortDate(job.applied_at) : ""}
        {job.follow_up_on && !followUpDue && !job.silence_until && <> · follow up {shortDate(job.follow_up_on)}</>}
      </span>
      {job.status === "applied" && job.silence_until && (
        <span className="tracking-note" title="The advert says no reply by then means no, so there's no follow-up.">
          {job.silence_until <= localToday()
            ? <>Their window ended {shortDate(job.silence_until)}.</>
            : <>They say no reply by {shortDate(job.silence_until)} means no.</>}
        </span>
      )}
      {job.status === "applied" && job.silence_until && job.silence_until <= localToday() && (
        <button disabled={busy} onClick={() => run(() => api.setStatus(job.id, "no_reply"))}>Close as no response</button>
      )}
      <label className="status-pick">
        <span className="visually-hidden">What happened</span>
        <select value={job.status} disabled={busy} onChange={(e) => run(() => api.setStatus(job.id, e.target.value as JobStatus))}>
          {AFTER_APPLYING.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </label>
      {followUpDue && (
        <span className="tracking-due">
          <strong>Follow-up due.</strong>
          <button
            className="quiet"
            onClick={() => void navigator.clipboard.writeText(followUpMessage(job)).then(() => setCopied(true))}
            title={followUpMessage(job)}
          >
            {copied ? "Message copied" : "Copy message"}
          </button>
          <button className="primary" disabled={busy} onClick={() => run(() => api.followUp(job.id, "done"))}>Mark done</button>
        </span>
      )}
      {/* The rarely used actions live under the three dots, so the bar has one main action. */}
      {job.status === "applied" && (
        <details className="tracking-more">
          <summary aria-label="More" title="More">···</summary>
          <div className="tracking-more-list">
            <button className="quiet" disabled={busy} onClick={() => run(() => api.undoApplied(job.id))} title="Undo Mark applied">
              Undo applied
            </button>
            {followUpDue && (
              <button className="quiet" disabled={busy} onClick={() => run(() => api.followUp(job.id, "snooze"))}>
                Remind me in 3 days
              </button>
            )}
          </div>
        </details>
      )}
      {error && <span className="error-text" role="alert">{error}</span>}
    </div>
  );
}
