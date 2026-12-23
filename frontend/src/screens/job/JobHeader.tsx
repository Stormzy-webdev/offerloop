import { useEffect, useRef, useState, type ReactNode } from "react";
import { showDateChips } from "./dateChips";
import { api, type EditableJobField, type FreshnessInfo, type JobView } from "../../api/client";
import { DeleteJob } from "./DeleteJob";

const WORK_TYPES: Record<string, string> = { onsite: "On-site", hybrid: "Hybrid", remote: "Remote" };

const FIELDS: { field: EditableJobField; label: string; type?: "date" }[] = [
  { field: "title", label: "Job title" },
  { field: "company", label: "Company" },
  { field: "location", label: "Location" },
  { field: "work_type", label: "Work type (onsite, hybrid, remote)" },
  { field: "salary", label: "Salary" },
  { field: "contact_person", label: "Contact person" },
  { field: "source_url", label: "Advert link (https://…)" },
  { field: "date_posted", label: "Posted on", type: "date" },
  { field: "closing_date", label: "Closes on", type: "date" },
];

/** A "..." button that opens a small menu, closed by a click elsewhere or Escape. */
function MoreMenu({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  return (
    <span className="more-menu" ref={box}>
      <button className="small-button icon-dots" onClick={() => setOpen(!open)} aria-haspopup="menu" aria-expanded={open} aria-label={label} title={label}>
        <span aria-hidden="true">···</span>
      </button>
      {open && <div className="more-menu-list" role="menu">{children}</div>}
    </span>
  );
}

function daysText(days: number): string {
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  return `${days} days ago`;
}

/** "New · posted 2 days ago", with where the date came from on hover. */
function FreshnessChip({ info, userSet }: { info: FreshnessInfo; userSet: boolean }) {
  const posted = info.days_ago === null ? "posting date unknown" : `posted ${daysText(info.days_ago)}`;
  const source = userSet ? "You set this date." : info.basis ? `Read from "${info.basis}" in the advert.` : "The advert doesn't say when it was posted.";
  return (
    <span className={`chip fresh-${info.label.toLowerCase()}`} title={source}>
      {info.label === "Unknown" ? "" : `${info.label} · `}
      {posted}
    </span>
  );
}

function ClosingChip({ days }: { days: number }) {
  if (days < 0) return <span className="chip closed">Closed {-days === 1 ? "yesterday" : `${-days} days ago`}</span>;
  const text = days === 0 ? "Closes today" : days === 1 ? "Closes tomorrow" : `Closes in ${days} days`;
  return <span className={`chip ${days <= 3 ? "closing-soon" : ""}`}>{text}</span>;
}

/** Title, company and dates, with a small inline form to correct what was read from the advert. */
export function JobHeader({ view, onEdited, onDeleted }: { view: JobView; onEdited: () => Promise<void>; onDeleted: () => void }) {
  const { job, freshness } = view;
  const canDelete = job.status === "saved" || job.status === "skipped" || job.status === "expired";
  const [editing, setEditing] = useState(false);
  const [showAdvert, setShowAdvert] = useState(false);
  const [draft, setDraft] = useState<Partial<Record<EditableJobField, string>>>({});
  const [error, setError] = useState("");

  const meta = [job.company, job.location, job.work_type ? WORK_TYPES[job.work_type] : null].filter(Boolean);
  // Non-breaking spaces, so a salary never splits in the middle of a number.
  const salary = job.salary ? job.salary.replace(/ /g, "\u00a0") : null;

  function startEditing() {
    const values: Partial<Record<EditableJobField, string>> = {};
    for (const { field } of FIELDS) values[field] = job[field] ?? "";
    setDraft(values);
    setError("");
    setEditing(true);
  }

  async function save() {
    // Send only what changed, so untouched fields stay Claude's (and can still be updated by it).
    const changes: Partial<Record<EditableJobField, string | null>> = {};
    for (const { field } of FIELDS) {
      const value = (draft[field] ?? "").trim();
      if (value !== (job[field] ?? "")) changes[field] = value || null;
    }
    try {
      if (Object.keys(changes).length > 0) await api.editJob(job.id, changes);
      setEditing(false);
      await onEdited();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't save those details.");
    }
  }

  return (
    <header className="job-head">
      <div className="job-head-main">
        <p className="job-meta">{meta.length > 0 ? meta.join(" · ") : "Details are read from the advert when you analyse it."}</p>
        <h1>{job.title || "Untitled job"}</h1>
        {(salary || showDateChips(job.status)) && (
          <p className="job-facts">
            {salary && <span className="chip">{salary}</span>}
            {showDateChips(job.status) && <FreshnessChip info={freshness} userSet={job.user_edits.includes("date_posted")} />}
            {showDateChips(job.status) && freshness.closing_in_days !== null && <ClosingChip days={freshness.closing_in_days} />}
          </p>
        )}
      </div>
      <div className="job-head-side">
        {job.source_url && (
          <a className="button-link small-button" href={job.source_url} target="_blank" rel="noreferrer" title={job.source_url}>
            Open advert
          </a>
        )}
        <button className="small-button" onClick={() => setShowAdvert(!showAdvert)} aria-expanded={showAdvert}>
          {showAdvert ? "Hide advert" : "Show advert"}
        </button>
        <button className="small-button" onClick={editing ? () => setEditing(false) : startEditing} aria-expanded={editing}>
          {editing ? "Cancel edit" : "Edit details"}
        </button>
        {canDelete && (
          <MoreMenu label="More actions">
            <DeleteJob jobId={job.id} label="Delete job" className="menu-item danger" onDeleted={onDeleted} />
          </MoreMenu>
        )}
      </div>

      {editing && (
        <form className="job-edit" onSubmit={(event) => { event.preventDefault(); void save(); }}>
          {FIELDS.map(({ field, label, type }) => (
            <label key={field}>
              {label}
              <input
                type={type ?? "text"}
                value={draft[field] ?? ""}
                onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}
              />
            </label>
          ))}
          <div className="job-edit-actions">
            <button type="submit" className="primary">Save details</button>
            {error && <span className="error-text" role="alert">{error}</span>}
          </div>
        </form>
      )}

      {showAdvert && <pre className="advert">{job.raw_text}</pre>}
    </header>
  );
}
