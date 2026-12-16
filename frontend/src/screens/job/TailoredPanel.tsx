import { useState } from "react";
import { api, isBlocked, type CVLine, type LineAction, type TailoredCV } from "../../api/client";

const SECTION_NAMES: Record<string, string> = {
  profile: "Profile",
  skills: "Skills",
  experience: "Experience",
  projects: "Projects",
  education: "Education",
  additional: "Additional",
};

const STATE_TEXT: Record<CVLine["state"], string> = {
  proposed: "To review",
  accepted: "Accepted",
  rejected: "Kept original",
  edited: "Your edit",
};

/**
 * The tailored CV, line by line. Unchanged lines are just shown. Changed
 * lines show the facts they came from underneath, so checking them takes a
 * glance. A line that claims something its facts don't say is blocked until
 * you edit it or override the check. Anything left "To review" goes into the
 * PDF in its original wording.
 */
export function TailoredPanel({ tailored, onChange }: { tailored: TailoredCV; onChange: (cv: TailoredCV) => void }) {
  const [error, setError] = useState("");
  const toReview = tailored.lines.filter((line) => line.state === "proposed");
  const blocked = tailored.lines.filter(isBlocked);
  const acceptable = toReview.filter((line) => !isBlocked(line)).length;
  const changed = tailored.lines.filter((line) => line.change_type !== "unchanged").length;

  async function act(line: CVLine, action: LineAction, text?: string) {
    setError("");
    try {
      onChange(await api.lineAction(tailored.id, line.id, action, text));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't update that line.");
    }
  }

  async function acceptAll() {
    setError("");
    try {
      const result = await api.acceptAll(tailored.id);
      onChange(result.tailored);
      if (result.left_blocked > 0) {
        setError(`${result.left_blocked} blocked ${result.left_blocked === 1 ? "line needs" : "lines need"} an edit or an override.`);
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't accept the changes.");
    }
  }

  // Group lines by section, keeping Claude's order.
  const sections: { name: string; lines: CVLine[] }[] = [];
  for (const line of tailored.lines) {
    const last = sections[sections.length - 1];
    if (last && last.name === line.section) last.lines.push(line);
    else sections.push({ name: line.section, lines: [line] });
  }

  return (
    <section className="panel tailored" aria-labelledby="tailored-title">
      <div className="tailored-head">
        <h2 id="tailored-title">Tailored CV</h2>
        <span className="muted small">
          {changed} of {tailored.lines.length} lines changed
          {toReview.length > 0 && <> · <strong className="to-review">{toReview.length} to review</strong></>}
          {blocked.length > 0 && <> · <strong className="blocked-count">{blocked.length} blocked</strong></>}
        </span>
        <button className="primary" onClick={acceptAll} disabled={acceptable === 0}>
          Accept all
        </button>
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}

      <div className="cv-paper">
        <p className={`cv-headline ${tailored.headline_check.ok ? "" : "line-blocked"}`}>
          {tailored.headline}
          {!tailored.headline_check.ok && (
            <span className="line-problems">{tailored.headline_check.problems.join(" ")}</span>
          )}
        </p>
        {sections.map((section, index) => (
          <div key={`${section.name}-${index}`} className="cv-section">
            <h3>{SECTION_NAMES[section.name] ?? section.name}</h3>
            <ul>
              {section.lines.map((line) => (
                <Line key={line.id} line={line} onAct={(action, text) => act(line, action, text)} />
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

function Line({ line, onAct }: { line: CVLine; onAct: (action: LineAction, text?: string) => Promise<void> }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(line.text);
  const blocked = isBlocked(line);

  if (line.change_type === "unchanged" && line.state === "accepted" && !blocked) {
    return <li className="line unchanged">{line.text}</li>;
  }

  async function saveEdit() {
    await onAct("edit", draft.trim());
    setEditing(false);
  }

  return (
    <li className={`line changed state-${line.state} ${blocked ? "line-blocked" : ""}`}>
      {editing ? (
        <form className="line-edit" onSubmit={(event) => { event.preventDefault(); void saveEdit(); }}>
          <textarea value={draft} onChange={(event) => setDraft(event.target.value)} rows={3} autoFocus />
          <div className="line-actions">
            <button type="submit" className="primary" disabled={!draft.trim()}>Save edit</button>
            <button type="button" className="quiet" onClick={() => { setDraft(line.text); setEditing(false); }}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <p className="line-text">{line.text}</p>
      )}

      {blocked && (
        <ul className="line-problems">
          {line.check.problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      )}
      {blocked && line.check.found_in.length > 0 && (
        <div className="line-hints">
          <span className="line-hints-label">True elsewhere in your facts?</span>
          {line.check.found_in.map((hint) => (
            <div key={hint.key} className="line-hint">
              <span>
                <strong>{hint.label}</strong> has {hint.covers.join(", ")}
              </span>
              <button onClick={() => void onAct("add_source", hint.key)}>Add as source</button>
            </div>
          ))}
        </div>
      )}
      {line.check.flags.length > 0 && <p className="line-flags">{line.check.flags.join("; ")}</p>}

      {line.state !== "rejected" && line.original_text !== line.text && (
        <p className="line-source">
          <span className="line-source-label">Your facts</span> {line.original_text}
        </p>
      )}

      {!editing && (
        <div className="line-actions">
          <span className={`line-state state-${line.state}`}>{STATE_TEXT[line.state]}</span>
          {line.change_type !== "unchanged" && <span className="muted small">{line.change_type}</span>}
          {line.state !== "accepted" && line.state !== "edited" && (
            <button onClick={() => void onAct("accept")} disabled={blocked} title={blocked ? "Edit or override first" : undefined}>
              {line.state === "rejected" ? "Use suggestion" : "Accept"}
            </button>
          )}
          {line.state !== "rejected" && <button onClick={() => void onAct("reject")}>Keep original</button>}
          <button onClick={() => { setDraft(line.text); setEditing(true); }}>Edit</button>
          {blocked && (
            <button className="override" onClick={() => void onAct("override")}>
              Override check
            </button>
          )}
          {line.override_at && <span className="muted small">Check overridden</span>}
          {line.reason && <span className="line-reason muted small">{line.reason}</span>}
        </div>
      )}
    </li>
  );
}
