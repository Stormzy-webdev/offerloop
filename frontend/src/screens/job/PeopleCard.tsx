import { useCallback, useEffect, useState } from "react";
import { announceChange } from "../../theme/theme";
import { api, type People, type Person } from "../../api/client";

const EMPTY = { name: "", role: "", link: "", note: "" };

/**
 * People you contact about this job (the recruiter, an engineer on the team), added by
 * hand. "Message sent" logs a message you sent yourself; it counts toward your weekly
 * message goal and can be undone. Offerloop never sends anything or looks anyone up.
 */
export function PeopleCard({ jobId, contactHint }: { jobId: number; contactHint?: string | null }) {
  const [data, setData] = useState<People | null>(null);
  const [editing, setEditing] = useState<Person | "new" | null>(null);
  const [draft, setDraft] = useState(EMPTY);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.getPeople(jobId).then(setData).catch(() => setError("Couldn't load people."));
  }, [jobId]);
  useEffect(load, [load]);

  function startEditing(person: Person | "new") {
    setDraft(person === "new" ? { ...EMPTY, name: contactHint?.split(",")[0]?.trim() ?? "" } : { ...person });
    setError("");
    setEditing(person);
  }

  async function save() {
    try {
      if (editing === "new") await api.addPerson(jobId, draft);
      else if (editing) await api.updatePerson(editing.id, draft);
      setEditing(null);
      load();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't save that person.");
    }
  }

  async function sent(personId: number | null) {
    setData(await api.logMessage(jobId, personId));
    announceChange(); // the top bar's message count
  }

  async function undo(eventId: number) {
    await api.undoMessage(eventId);
    load();
    announceChange();
  }

  if (!data) return null;
  const count = (personId: number) => data.messages.filter((m) => m.person_id === personId).length;
  const general = data.messages.filter((m) => m.person_id === null);

  return (
    <section className="panel people" aria-labelledby="people-title">
      <h2 id="people-title">
        People
        <span className="count">{data.messages.length > 0 ? `${data.messages.length} messaged` : "Added by hand"}</span>
      </h2>
      {error && <p className="error-text" role="alert">{error}</p>}
      <ul className="people-list">
        {data.people.map((person) => (
          <li key={person.id}>
            <div>
              <strong>{person.name}</strong>
              {person.role && <span className="muted"> · {person.role}</span>}
              {person.link && <div className="small muted">{person.link}</div>}
              {person.note && <div className="small">{person.note}</div>}
            </div>
            <div className="people-actions">
              <button onClick={() => void sent(person.id)}>Message sent{count(person.id) > 0 ? ` (${count(person.id)})` : ""}</button>
              <button className="quiet" onClick={() => startEditing(person)}>Edit</button>
            </div>
          </li>
        ))}
      </ul>

      {editing ? (
        <form className="people-form" onSubmit={(event) => { event.preventDefault(); void save(); }}>
          <label>Name<input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} autoFocus /></label>
          <label>Role<input value={draft.role} onChange={(e) => setDraft({ ...draft, role: e.target.value })} placeholder="Recruiter, engineering lead…" /></label>
          <label>Link<input value={draft.link} onChange={(e) => setDraft({ ...draft, link: e.target.value })} placeholder="Their LinkedIn, if you found it" /></label>
          <label>Note<input value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} /></label>
          <div className="people-actions">
            <button type="submit" className="primary" disabled={!draft.name.trim()}>Save</button>
            <button type="button" className="quiet" onClick={() => setEditing(null)}>Cancel</button>
            {editing !== "new" && (
              <button type="button" className="quiet" onClick={async () => { await api.deletePerson(editing.id); setEditing(null); load(); }}>
                Remove
              </button>
            )}
          </div>
        </form>
      ) : (
        <div className="people-actions">
          <button onClick={() => startEditing("new")}>Add a person</button>
          <button className="quiet" onClick={() => void sent(null)} title="Log a message you sent for this job, without naming someone">
            Message sent{general.length > 0 ? ` (${general.length})` : ""}
          </button>
        </div>
      )}

      {data.messages.length > 0 && (
        <details className="people-log">
          <summary>Messages logged ({data.messages.length})</summary>
          <ul>
            {data.messages.map((message) => {
              const person = data.people.find((p) => p.id === message.person_id);
              return (
                <li key={message.id}>
                  {new Date(message.at).toLocaleDateString("en-ZA", { day: "numeric", month: "short" })}
                  {person ? ` · ${person.name}` : ""}
                  <button className="quiet" onClick={() => void undo(message.id)}>Undo</button>
                </li>
              );
            })}
          </ul>
        </details>
      )}
    </section>
  );
}
