import { useEffect, useState } from "react";
import { api, type Job } from "../../api/client";

/**
 * Private notes on this job: who you spoke to, what they asked, salary talk.
 * Saved when you click away (blur), so there's no Save button to forget.
 * Notes stay on this computer; they're never part of a Claude prompt.
 */
export function Notes({ job, onSaved }: { job: Job; onSaved: (job: Job) => void }) {
  const [text, setText] = useState(job.notes);
  const [state, setState] = useState<"" | "saving" | "saved" | "error">("");

  // Another job opened in the same screen: show its notes.
  useEffect(() => {
    setText(job.notes);
    setState("");
  }, [job.id, job.notes]);

  async function save() {
    if (text.trim() === job.notes) return;
    setState("saving");
    try {
      onSaved(await api.saveNotes(job.id, text));
      setState("saved");
    } catch {
      setState("error");
    }
  }

  return (
    <section className="panel notes" aria-labelledby="notes-title">
      <h2 id="notes-title">
        Notes
        <span className="count" role="status">
          {state === "saving" ? "Saving…" : state === "saved" ? "Saved" : state === "error" ? "Couldn't save" : "Only you see these"}
        </span>
      </h2>
      <label className="visually-hidden" htmlFor="job-notes">Notes on this job</label>
      <textarea
        id="job-notes"
        value={text}
        rows={4}
        maxLength={5000}
        placeholder="Who you spoke to, what they asked, anything to remember…"
        onChange={(event) => { setText(event.target.value); setState(""); }}
        onBlur={() => void save()}
      />
    </section>
  );
}
