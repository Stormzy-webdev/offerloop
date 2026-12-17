import { useState } from "react";
import { AFTER_APPLYING, api, type Job, type JobStatus } from "../../api/client";

/** Today as YYYY-MM-DD in local time, to compare with follow_up_on. */
function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

/**
 * A short, polite check-in to send yourself, a week after applying. Built
 * from the job's own details in code (no Claude call), so nothing in it can
 * be made up. "Lindiwe Dube, Talent Partner" becomes "Hi Lindiwe".
 */
export function followUpMessage(job: Job): string {
  const firstName = job.contact_person?.split(/[,(]/)[0]?.trim().split(/\s+/)[0];
  const role = job.title ? `the ${job.title} role` : "the role";
  const at = job.company ? ` at ${job.company}` : "";
  const when = job.applied_at ? ` on ${new Date(job.applied_at).toLocaleDateString("en-ZA", { day: "numeric", month: "long" })}` : "";
  return [
    `Hi ${firstName || "there"},`,
    "",
    `I applied for ${role}${at}${when} and wanted to check in. I'm still very interested, and I'm happy to send anything else that would help.`,
    "",
    "Thank you for your time.",
    "Kind regards",
  ].join("\n");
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

  if (job.status === "skipped") {
    return (
      <div className="tracking">
        <span className="tracking-note">You decided not to apply.</span>
        <button className="quiet" disabled={busy} onClick={() => run(() => api.setStatus(job.id, "saved"))}>
          Move back to To do
        </button>
        {error && <span className="error-text" role="alert">{error}</span>}
      </div>
    );
  }

  const followUpDue = job.status === "applied" && job.follow_up_on !== null && job.follow_up_on <= localToday();
  return (
    <div className={`tracking${followUpDue ? " due" : ""}`}>
      <span className="tracking-note">
        Applied {job.applied_at ? shortDate(job.applied_at) : ""}
        {job.follow_up_on && !followUpDue && <> · follow up {shortDate(job.follow_up_on)}</>}
      </span>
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
      {job.status === "applied" && (
        <button className="quiet" disabled={busy} onClick={() => run(() => api.undoApplied(job.id))} title="Undo Mark applied">
          Undo
        </button>
      )}
      {followUpDue && (
        <span className="tracking-due">
          <strong>Time to follow up.</strong> Send a short check-in yourself, then
          <button
            className="quiet"
            onClick={() => void navigator.clipboard.writeText(followUpMessage(job)).then(() => setCopied(true))}
            title={followUpMessage(job)}
          >
            {copied ? "Message copied" : "Copy a message"}
          </button>
          <button className="primary" disabled={busy} onClick={() => run(() => api.followUp(job.id, "done"))}>Done</button>
          <button className="quiet" disabled={busy} onClick={() => run(() => api.followUp(job.id, "snooze"))} title="Remind me in 3 days">
            Later
          </button>
        </span>
      )}
      {error && <span className="error-text" role="alert">{error}</span>}
    </div>
  );
}
