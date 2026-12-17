import { useEffect, useState } from "react";
import { api, STATUS_LABEL, type JobEvent, type JobStatus } from "../../api/client";

/** Plain words for an event. Events that aren't worth showing (internal bookkeeping) return null. */
function describe(event: JobEvent): string | null {
  const data = event.data;
  switch (event.type) {
    case "saved": return "Saved";
    case "imported": return "Imported from your old app";
    case "analysed": return "Analysed";
    case "pdf_made": return `PDF made (${String(data.pages ?? "?")} ${data.pages === 1 ? "page" : "pages"})`;
    case "applied": return "Marked applied";
    case "status": return `Status: ${STATUS_LABEL[data.to as JobStatus] ?? String(data.to)}`;
    case "followed_up": return "Followed up";
    case "follow_up_snoozed": return "Follow-up pushed back";
    case "message_sent": return "Message sent";
    case "factcheck_override": return "Fact check overridden on a line";
    default: return null;
  }
}

/** A folded list of what happened to this job and when, from the event log. */
export function History({ jobId, refreshKey }: { jobId: number; refreshKey: string }) {
  const [events, setEvents] = useState<JobEvent[]>([]);
  useEffect(() => {
    api.getEvents(jobId).then(setEvents).catch(() => undefined);
  }, [jobId, refreshKey]);

  const rows = events.map((event) => ({ event, text: describe(event) })).filter((row) => row.text !== null);
  if (rows.length === 0) return null;
  return (
    <details className="panel history">
      <summary>History <span className="count">{rows.length}</span></summary>
      <ol>
        {[...rows].reverse().map(({ event, text }) => (
          <li key={event.id} className={event.undone_at ? "undone" : ""}>
            <span className="muted small">{new Date(event.at).toLocaleDateString("en-ZA", { day: "numeric", month: "short" })}</span>
            <span>{text}{event.undone_at ? " (undone)" : ""}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}
