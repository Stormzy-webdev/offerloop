import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink } from "react-router-dom";
import { AFTER_APPLYING, api, STATUS_LABEL, type JobListItem, type JobStatus } from "../api/client";
import { announceChange } from "../theme/theme";
import { VERDICT_CLASS } from "./Jobs";
import "./Pipeline.css";

/** Board columns. Closed gathers every way a job can end, so moving there asks for the reason. */
type ColumnId = "saved" | "applied" | "screening" | "interview" | "offer" | "closed";
const COLUMNS: { id: ColumnId; label: string; statuses: JobStatus[] }[] = [
  { id: "saved", label: "Saved", statuses: ["saved"] },
  { id: "applied", label: "Applied", statuses: ["applied"] },
  { id: "screening", label: "Screening", statuses: ["replied"] },
  { id: "interview", label: "Interview", statuses: ["interview"] },
  { id: "offer", label: "Offer", statuses: ["offer"] },
  { id: "closed", label: "Closed", statuses: ["rejected", "no_reply", "withdrawn", "expired", "skipped"] },
];
const COLUMN_STATUS: Partial<Record<ColumnId, JobStatus>> = {
  saved: "saved", applied: "applied", screening: "replied", interview: "interview", offer: "offer",
};

const wasApplied = (status: JobStatus) => AFTER_APPLYING.some((s) => s.value === status);

/** The statuses a job can move to from where it is (the same rules as the backend's tracking.py). */
function allowedStatuses(status: JobStatus): JobStatus[] {
  return wasApplied(status) ? AFTER_APPLYING.map((s) => s.value) : ["saved", "skipped", "expired"];
}

/** The reasons offered when a job is moved to Closed. */
function closedReasons(status: JobStatus): JobStatus[] {
  return wasApplied(status) ? ["rejected", "no_reply", "withdrawn"] : ["expired", "skipped"];
}

const REASON_LABEL: Partial<Record<JobStatus, string>> = {
  rejected: "Rejected", no_reply: "No response", withdrawn: "Withdrawn", expired: "Expired (advert closed)", skipped: "Not applying",
};

/**
 * Every job as a card in the column for its stage. Drag a card to move it, or use
 * the select on the card (the keyboard way). Applying isn't done here: Mark applied on
 * the job keeps a copy of the CV you sent, so a drop on Applied explains that instead.
 */
export function Pipeline() {
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [message, setMessage] = useState("");
  const [asking, setAsking] = useState<JobListItem | null>(null); // a job waiting for its closing reason
  const [dragging, setDragging] = useState<number | null>(null);
  // The last move, offered as "Undo" for a few seconds.
  const [undo, setUndo] = useState<{ item: JobListItem; text: string } | null>(null);
  const undoTimer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(undoTimer.current), []);

  const load = useCallback(() => {
    api.listJobs().then(setJobs).catch(() => setMessage("Couldn't load your jobs."));
  }, []);
  useEffect(load, [load]);

  async function setStatus(item: JobListItem, status: JobStatus) {
    setMessage("");
    try {
      await api.setStatus(item.job.id, status);
      load();
      announceChange();
      setUndo({ item, text: `Moved ${item.job.title || "the job"} to ${STATUS_LABEL[status]}.` });
      window.clearTimeout(undoTimer.current);
      undoTimer.current = window.setTimeout(() => setUndo(null), 8000);
    } catch (failure) {
      setMessage(failure instanceof Error ? failure.message : "Couldn't move that job.");
    }
  }

  async function undoMove() {
    if (!undo) return;
    const { item } = undo;
    setUndo(null);
    window.clearTimeout(undoTimer.current);
    try {
      // Moving out of Applied clears the follow-up date, so send the old one back.
      await api.setStatus(item.job.id, item.job.status, item.job.follow_up_on);
      load();
      announceChange();
    } catch (failure) {
      setMessage(failure instanceof Error ? failure.message : "Couldn't undo that.");
    }
  }

  function drop(column: ColumnId) {
    const item = jobs.find((j) => j.job.id === dragging);
    setDragging(null);
    if (!item) return;
    if (COLUMNS.find((c) => c.id === column)!.statuses.includes(item.job.status)) return; // same column
    if (column === "closed") return setAsking(item);
    if (column === "applied" && !wasApplied(item.job.status)) {
      return setMessage("To mark a job applied, open it and use Mark applied. That keeps a copy of the CV you sent.");
    }
    void setStatus(item, COLUMN_STATUS[column]!);
  }

  const renderCard = (item: JobListItem) => (
    <Card key={item.job.id} item={item} onDragStart={() => setDragging(item.job.id)} onDragEnd={() => setDragging(null)} onStatus={(s) => void setStatus(item, s)} />
  );

  return (
    <div className="pipeline">
      <h1>Pipeline</h1>
      {message && <p className="notice caution" role="status">{message}</p>}
      <div className="board">
        {COLUMNS.map((column) => {
          const cards = jobs.filter((j) => column.statuses.includes(j.job.status));
          return (
            <section
              key={column.id}
              className="column"
              aria-label={`${column.label}, ${cards.length} jobs`}
              onDragOver={(event) => event.preventDefault()}
              onDrop={() => drop(column.id)}
            >
              <h2>{column.label} <span className="count num">{cards.length}</span></h2>
              {cards.length === 0 && (
                <p className="column-empty muted">{dragging !== null ? "Drop a card here" : "Nothing here"}</p>
              )}
              {column.id === "closed" ? (
                // Closed gathers several endings, so group them under small labels.
                column.statuses.map((status) => {
                  const group = cards.filter((j) => j.job.status === status);
                  if (group.length === 0) return null;
                  return (
                    <div key={status} className="closed-group">
                      <h3>{REASON_LABEL[status]} <span className="num">{group.length}</span></h3>
                      <ul>{group.map(renderCard)}</ul>
                    </div>
                  );
                })
              ) : (
                <ul>{cards.map(renderCard)}</ul>
              )}
            </section>
          );
        })}
      </div>

      {undo && (
        <div className="undo-toast" role="status">
          <span>{undo.text}</span>
          <button onClick={() => void undoMove()}>Undo</button>
        </div>
      )}

      {asking && (
        <div className="reason" role="alertdialog" aria-label="Why is it closed?">
          <p>
            <strong>{asking.job.title || "This job"}</strong>: why is it closed?
          </p>
          <div className="reason-buttons">
            {closedReasons(asking.job.status).map((status) => (
              <button key={status} onClick={() => { const item = asking; setAsking(null); void setStatus(item, status); }}>
                {REASON_LABEL[status]}
              </button>
            ))}
            <button className="quiet" onClick={() => setAsking(null)}>Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}

function Card({ item, onDragStart, onDragEnd, onStatus }: { item: JobListItem; onDragStart: () => void; onDragEnd: () => void; onStatus: (status: JobStatus) => void }) {
  const { job, score, verdict } = item;
  const days = job.applied_at ? Math.max(Math.floor((Date.now() - new Date(job.applied_at).getTime()) / 86_400_000), 0) : null;
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  // Close the menu on a click elsewhere or Escape.
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => !menuRef.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);
  const title = job.title || "Untitled job";
  return (
    <li className="card-item" draggable onDragStart={onDragStart} onDragEnd={onDragEnd}>
      <NavLink to={`/jobs/${job.id}`} className="card-link" title={title}>
        {score !== null && verdict ? (
          <span className={`score-tile num ${VERDICT_CLASS[verdict]}`}>{score}</span>
        ) : wasApplied(job.status) ? null : (
          <span className="score-tile empty">new</span>
        )}
        <span className="rail-text">
          <span className="rail-title">{title}</span>
          <span className="rail-meta card-meta">
            <span className="card-company">{job.company || "Company not read yet"}</span>
            {days !== null && <span className="card-age">{days === 0 ? "today" : `${days}d`}</span>}
          </span>
        </span>
      </NavLink>
      <div className="card-menu" ref={menuRef}>
        <button className="quiet card-menu-button" aria-haspopup="menu" aria-expanded={open} aria-label={`Move ${title}`} onClick={() => setOpen(!open)}>
          ···
        </button>
        {open && (
          <ul className="card-menu-list" role="menu">
            {allowedStatuses(job.status).map((status) => (
              <li key={status} role="none">
                <button
                  role="menuitemradio"
                  aria-checked={status === job.status}
                  className={`menu-item${status === job.status ? " current" : ""}`}
                  onClick={() => { setOpen(false); if (status !== job.status) onStatus(status); }}
                >
                  {STATUS_LABEL[status]}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}
