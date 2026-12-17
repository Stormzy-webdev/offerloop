import { useEffect, useRef, useState, type ReactNode } from "react";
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
 * The headline under your name. Your own (from contact details) is used until
 * you accept the suggestion; a suggestion that fails the check can't be used.
 */
function Headline({ tailored, ownHeadline, onChange, onError }: {
  tailored: TailoredCV;
  ownHeadline: string;
  onChange: (cv: TailoredCV) => void;
  onError: (message: string) => void;
}) {
  const same = tailored.headline.trim() === ownHeadline.trim();
  if (same || !tailored.headline.trim()) return <p className="cv-headline">{ownHeadline}</p>;

  const blocked = !tailored.headline_check.ok;
  const usesNew = tailored.headline_state === "accepted" && !blocked;

  async function act(action: "accept" | "reject") {
    try {
      onChange(await api.headlineAction(tailored.id, action));
    } catch (failure) {
      onError(failure instanceof Error ? failure.message : "Couldn't update the headline.");
    }
  }

  return (
    <div className={`line changed headline-line state-${tailored.headline_state} ${blocked ? "line-blocked" : ""}`}>
      <div className="version">
        <span className="version-label">Suggested headline{usesNew && <span className="in-cv-tag">In your CV</span>}</span>
        <span className="cv-headline">{tailored.headline}</span>
      </div>
      <div className="version">
        <span className="version-label">Yours{!usesNew && <span className="in-cv-tag">In your CV</span>}</span>
        <span className="muted">{ownHeadline || "No headline in your contact details"}</span>
      </div>
      {blocked && <p className="line-problems">{tailored.headline_check.problems.join(" ")}</p>}
      <div className="line-actions">
        {tailored.headline_state === "proposed" && <span className="to-review small">To review</span>}
        {!usesNew && (
          <button onClick={() => void act("accept")} disabled={blocked} title={blocked ? "It names something your facts don't show" : undefined}>
            Use suggestion
          </button>
        )}
        {tailored.headline_state !== "rejected" && <button onClick={() => void act("reject")}>Keep mine</button>}
      </div>
    </div>
  );
}

/**
 * The tailored CV, line by line. Unchanged lines are just shown. Changed
 * lines show the facts they came from underneath, so checking them takes a
 * glance. A line that claims something its facts don't say is blocked until
 * you edit it or override the check. Anything left "To review" goes into the
 * PDF in its original wording.
 */
export function TailoredPanel({ tailored, ownHeadline, onChange, sendBar }: {
  tailored: TailoredCV;
  ownHeadline: string;
  onChange: (cv: TailoredCV) => void;
  /** The PDF and "applied" controls; given how many lines are still to review. */
  sendBar?: (toReview: number, canAcceptAll: boolean) => ReactNode;
}) {
  const [error, setError] = useState("");
  const toReview = tailored.lines.filter((line) => line.state === "proposed");
  const blocked = tailored.lines.filter(isBlocked);
  const acceptable = toReview.filter((line) => !isBlocked(line)).length;
  const changed = tailored.lines.filter((line) => line.change_type !== "unchanged").length;

  // Keyboard review: one line "has focus". J / K move between lines still to
  // review, A accepts it, O keeps the original. After A or O the line leaves the
  // review list, so focus moves on to the next one by itself.
  const [focusId, setFocusId] = useState<string | null>(null);
  useEffect(() => {
    if (focusId && toReview.some((line) => line.id === focusId)) return;
    const from = focusId ? tailored.lines.findIndex((line) => line.id === focusId) : -1;
    const next = tailored.lines.slice(from + 1).find((line) => line.state === "proposed") ?? toReview[0];
    setFocusId(next ? next.id : null);
  }, [tailored, focusId, toReview]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement;
      if (event.ctrlKey || event.altKey || event.metaKey || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      const index = toReview.findIndex((line) => line.id === focusId);
      const line = toReview[index];
      const key = event.key.toLowerCase();
      if (key === "j" && toReview.length > 0) setFocusId(toReview[Math.min(index + 1, toReview.length - 1)]!.id);
      else if (key === "k" && toReview.length > 0) setFocusId(toReview[Math.max(index - 1, 0)]!.id);
      else if (key === "a" && line && !isBlocked(line)) void act(line, "accept");
      else if (key === "o" && line) void act(line, "reject");
      else return;
      event.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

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
      <div className="tailored-top">
      <div className="tailored-head">
        <h2 id="tailored-title">Tailored CV</h2>
        <span className="muted small">
          {changed} of {tailored.lines.length} lines changed
          {toReview.length > 0 && <> · <strong className="to-review">{toReview.length} to review</strong></>}
          {blocked.length > 0 && <> · <strong className="blocked-count">{blocked.length} blocked</strong></>}
        </span>
        <button className={acceptable > 0 ? "primary" : ""} onClick={acceptAll} disabled={acceptable === 0}>
          Accept all
        </button>
      </div>
      {toReview.length > 0 && (
        <p className="keys-hint muted small">
          Keys: <kbd>J</kbd> <kbd>K</kbd> next / previous · <kbd>A</kbd> accept · <kbd>O</kbd> keep original
        </p>
      )}
      {error && <p className="error-text" role="alert">{error}</p>}
      {sendBar?.(toReview.length, acceptable > 0)}
      </div>

      <div className="cv-paper">
        <Headline tailored={tailored} ownHeadline={ownHeadline} onChange={onChange} onError={setError} />
        {sections.map((section, index) => (
          <div key={`${section.name}-${index}`} className="cv-section">
            <h3>{SECTION_NAMES[section.name] ?? section.name}</h3>
            <ul>
              {section.lines.map((line) => (
                <Line key={line.id} line={line} focused={line.id === focusId} onAct={(action, text) => act(line, action, text)} />
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

function Line({ line, focused, onAct }: {
  line: CVLine;
  focused: boolean;
  onAct: (action: LineAction, text?: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const ref = useRef<HTMLLIElement>(null);
  // Keep the focused line in view while moving with the keyboard.
  useEffect(() => {
    if (focused) ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [focused]);
  const [draft, setDraft] = useState(line.text);
  const blocked = isBlocked(line);

  if (line.change_type === "unchanged" && line.state === "accepted" && !blocked) {
    return <li className="line unchanged">{line.text}</li>;
  }

  // The new wording reaches the CV only once you accept or edit it and it passes
  // the check (or you override). Otherwise the CV uses the original. This mirrors
  // final_text() in backend/offerloop/tailoring.py.
  const usesNew = (line.state === "accepted" || line.state === "edited") && !blocked;
  // After "Keep original" the line's text is the original, so show Claude's version from proposed_text.
  const newText = line.state === "edited" ? line.text : line.proposed_text;
  // While a line waits for review, the suggestion stays fully readable: it's what you're deciding on.
  const dimOld = line.state === "proposed";

  async function saveEdit() {
    await onAct("edit", draft.trim());
    setEditing(false);
  }

  return (
    <li ref={ref} className={`line changed state-${line.state} ${blocked ? "line-blocked" : ""} ${focused ? "line-focused" : ""}`}>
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
        <div className="versions">
          <div className={`version ${usesNew ? "in-cv" : dimOld ? "" : "not-in-cv"}`}>
            <span className="version-label">
              {line.state === "edited" ? "Your edit" : "Suggested"}
              {usesNew && <span className="in-cv-tag">In your CV</span>}
            </span>
            <p className="version-text">{newText}</p>
          </div>
          <div className={`version ${usesNew ? "not-in-cv" : "in-cv"}`}>
            <span className="version-label">
              Original
              {!usesNew && <span className="in-cv-tag">In your CV</span>}
            </span>
            <p className="version-text">{line.original_text}</p>
          </div>
        </div>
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
