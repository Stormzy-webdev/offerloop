import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, isBlocked, type CVLine, type LeftOut, type LineAction, type TailoredCV } from "../../api/client";
import { BIG_REWRITE, changeRatio, wordDiff } from "./diff";

const SECTION_NAMES: Record<string, string> = {
  profile: "Profile",
  skills: "Skills",
  experience: "Experience",
  projects: "Projects",
  education: "Education",
  additional: "Additional",
};

const STATE_TEXT: Record<CVLine["state"], string> = {
  proposed: "",
  accepted: "Accepted",
  rejected: "Kept original",
  edited: "Your edit",
};

/**
 * "'TypeScript' isn't in the facts this line uses (job.x.b3)." and "The number 5 isn't in the facts..." become
 * one line, "Not in your facts: TypeScript, 5". Anything in another shape is kept as it is.
 */
export function shortProblems(problems: string[]): string[] {
  const missing: string[] = [];
  const other: string[] = [];
  for (const problem of problems) {
    const found = problem.match(/^(?:'(.+?)'|The (?:number|date) (.+?)) isn't in the facts this line uses/);
    if (found) missing.push(found[1] ?? found[2] ?? "");
    else other.push(problem);
  }
  return missing.length > 0 ? [`Not in your facts: ${missing.join(", ")}`, ...other] : other;
}

/** Old text to new text as tracked changes: removed words struck through, added words highlighted. */
function Tracked({ before, after }: { before: string; after: string }) {
  return (
    <>
      {wordDiff(before, after).map((part, index) =>
        part.kind === "same" ? (
          <span key={index}>{part.text}</span>
        ) : part.kind === "del" ? (
          <del key={index}>{part.text}</del>
        ) : (
          <ins key={index}>{part.text}</ins>
        ),
      )}
    </>
  );
}

/**
 * A suggested change on the page. A light edit is shown as tracked changes. A heavy
 * rewrite is hard to read that way ("Wrote Built a FastAPI REST service API with in..."),
 * so it shows the new text clean with the original small underneath, and a toggle
 * to see the tracked changes anyway.
 */
function Rewrite({ before, after }: { before: string; after: string }) {
  const [showChanges, setShowChanges] = useState(false);
  if (changeRatio(before, after) <= BIG_REWRITE) return <Tracked before={before} after={after} />;
  return (
    <>
      {showChanges ? <Tracked before={before} after={after} /> : after}
      <button type="button" className="toggle-changes" onClick={() => setShowChanges(!showChanges)}>
        {showChanges ? "Hide changes" : "Show changes"}
      </button>
    </>
  );
}

/**
 * The tailored CV as a page of paper, the way it will print, with Claude's
 * suggestions shown as tracked changes. Each changed line has a note in the
 * margin: why it changed, and Accept / Keep original / Edit.
 *
 * A line that claims something its facts don't say is blocked (tinted red)
 * until you edit it or override the check. Anything left unreviewed goes into
 * the PDF in its original wording. Accept all and Make PDF are in the action
 * bar at the bottom of the screen (SendBar).
 */
export function TailoredPanel({ tailored, ownHeadline, leftOut, cvProjects, onChange }: {
  tailored: TailoredCV;
  ownHeadline: string;
  leftOut: LeftOut[];
  cvProjects: { key: string; name: string }[];
  onChange: (cv: TailoredCV) => void;
}) {
  const [error, setError] = useState("");
  const sheetRef = useRef<HTMLDivElement>(null);
  useNoteLayout(sheetRef, tailored);
  const toReview = tailored.lines.filter((line) => line.state === "proposed");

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

  async function addBack(key: string) {
    setError("");
    try {
      onChange(await api.addLine(tailored.id, key));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't add that bullet.");
    }
  }

  async function moveProject(key: string, direction: "up" | "down") {
    setError("");
    try {
      onChange(await api.moveProject(tailored.id, key, direction));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't move that project.");
    }
  }

  async function removeLine(line: CVLine) {
    setError("");
    try {
      onChange(await api.removeLine(tailored.id, line.id));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't remove that bullet.");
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
    <section className="tailored" aria-labelledby="tailored-title">
      <div className="tailored-head">
        <h2 id="tailored-title" title="J and K move between suggestions, A accepts, O keeps the original (press ? for all keys)">
          Tailored CV
        </h2>
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}

      {/* Lines flow down the page. Each note sits in the margin level with its line. */}
      <div className="sheet" ref={sheetRef}>
        <Headline tailored={tailored} ownHeadline={ownHeadline} onChange={onChange} onError={setError} />
        {sections.map((section, index) => (
          <div key={`${section.name}-${index}`} className="sheet-section" role="group" aria-label={SECTION_NAMES[section.name] ?? section.name}>
            <h3 className="paper-heading">{SECTION_NAMES[section.name] ?? section.name}</h3>
            {section.lines.map((line) =>
              line.change_type === "added" ? (
                <AddedLine key={line.id} line={line} onRemove={() => void removeLine(line)} />
              ) : (
                <Line key={line.id} line={line} focused={line.id === focusId} onSelect={() => setFocusId(line.id)} onAct={(action, text) => act(line, action, text)} />
              ),
            )}
          </div>
        ))}
      </div>
      {cvProjects.length > 1 && <ProjectOrder projects={cvProjects} onMove={(key, direction) => void moveProject(key, direction)} />}
      {leftOut.length > 0 && <LeftOutList items={leftOut} onAdd={(key) => void addBack(key)} />}
    </section>
  );
}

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
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const suggested = tailored.headline.trim();
  const blocked = !tailored.headline_check.ok;
  const usesNew = tailored.headline_state === "accepted" && !blocked;

  async function saveEdit() {
    try {
      onChange(await api.headlineEdit(tailored.id, draft));
      setEditing(false);
    } catch (failure) {
      onError(failure instanceof Error ? failure.message : "Couldn't save the headline.");
    }
  }

  // Writing your own headline: replaces the line on the page until you save or cancel.
  if (editing) {
    return (
      <div className="sheet-row">
        <form className="paper line-edit" onSubmit={(event) => { event.preventDefault(); void saveEdit(); }}>
          <input value={draft} onChange={(event) => setDraft(event.target.value)} autoFocus aria-label="Headline" />
          <div className="note-actions">
            <button type="submit" className="primary" disabled={!draft.trim()}>Save headline</button>
            <button type="button" className="quiet" onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </form>
        <aside className="note"><span className="note-state">Headline · your own wording, fact-checked</span></aside>
      </div>
    );
  }
  const startEditing = () => { setDraft(usesNew ? tailored.headline : ownHeadline); setEditing(true); };

  if (!suggested || suggested === ownHeadline.trim()) {
    return (
      <div className="sheet-row">
        <p className="paper paper-headline" id="cv-headline">{ownHeadline}</p>
        <aside className="note">
          <div className="note-actions"><button className="quiet" onClick={startEditing}>Edit headline</button></div>
        </aside>
      </div>
    );
  }

  async function act(action: "accept" | "reject") {
    try {
      onChange(await api.headlineAction(tailored.id, action));
    } catch (failure) {
      onError(failure instanceof Error ? failure.message : "Couldn't update the headline.");
    }
  }

  return (
    <div className="sheet-row">
      <p id="cv-headline" className={`paper paper-headline ${blocked ? "blocked" : ""}`}>
        {tailored.headline_state === "proposed" || blocked ? (
          <Rewrite before={ownHeadline} after={tailored.headline} />
        ) : usesNew ? (
          tailored.headline
        ) : (
          ownHeadline
        )}
      </p>
      <aside className={`note ${tailored.headline_state === "proposed" ? "open" : ""} ${blocked ? "blocked" : ""}`}>
        <span className="note-state">Headline · {usesNew ? "using the suggestion" : tailored.headline_state === "rejected" ? "kept yours" : "suggested"}</span>
        {blocked && <p className="note-problem">{shortProblems(tailored.headline_check.problems).join(" ")}</p>}
        <div className="note-actions">
          {!usesNew && !blocked && (
            <button className="accept" onClick={() => void act("accept")}>
              Accept
            </button>
          )}
          {tailored.headline_state !== "rejected" && <button onClick={() => void act("reject")}>Keep mine</button>}
          <button className="quiet" onClick={startEditing}>Edit</button>
        </div>
      </aside>
    </div>
  );
}

function Line({ line, focused, onSelect, onAct }: {
  line: CVLine;
  focused: boolean;
  onSelect: () => void;
  onAct: (action: LineAction, text?: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(line.text);
  const ref = useRef<HTMLDivElement>(null);
  // Keep the focused line in view while moving with the keyboard.
  useEffect(() => {
    if (focused) ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [focused]);
  const blocked = isBlocked(line);

  // An untouched line is just text on the page, with an empty margin.
  if (line.change_type === "unchanged" && line.state === "accepted" && !blocked) {
    return (
      <div className="sheet-row">
        <p className="paper" id={`line-${line.id}`}>{line.text}</p>
        <PinButton line={line} onAct={onAct} />
      </div>
    );
  }

  // The new wording reaches the CV only once you accept or edit it and it passes
  // the check (or you override). Otherwise the CV uses the original. This mirrors
  // final_text() in backend/offerloop/tailoring.py.
  const usesNew = (line.state === "accepted" || line.state === "edited") && !blocked;
  // After "Keep original" the line's text is the original, so Claude's version is in proposed_text.
  const newText = line.state === "edited" ? line.text : line.proposed_text;

  async function saveEdit() {
    await onAct("edit", draft.trim());
    setEditing(false);
  }

  // What the page shows: the decision once made, tracked changes while it's open.
  let page;
  if (editing) {
    page = (
      <form className="line-edit" onSubmit={(event) => { event.preventDefault(); void saveEdit(); }}>
        <textarea value={draft} onChange={(event) => setDraft(event.target.value)} rows={3} autoFocus />
        <div className="note-actions">
          <button type="submit" className="primary" disabled={!draft.trim()}>Save edit</button>
          <button type="button" className="quiet" onClick={() => { setDraft(line.text); setEditing(false); }}>Cancel</button>
        </div>
      </form>
    );
  } else if (usesNew) {
    page = newText;
  } else if (line.state === "rejected") {
    page = line.original_text;
  } else {
    page = <Rewrite before={line.original_text} after={newText} />;
  }

  const open = line.state === "proposed" || blocked;
  // Buttons show on the selected card (click it, or J and K) and on blocked ones; the rest show their reason only.
  const showButtons = focused || blocked || line.state !== "proposed";
  return (
    <div className="sheet-row">
      <div
        ref={ref}
        id={`line-${line.id}`}
        className={`paper line state-${line.state} ${blocked ? "blocked" : ""} ${focused ? "focused" : ""} ${usesNew ? "uses-new" : ""}`}
      >
        {page}
      </div>
      <PinButton line={line} onAct={onAct} />
      <aside
        className={`note ${open ? "open" : ""} ${blocked ? "blocked" : ""} ${focused ? "focused" : ""} ${showButtons ? "" : "compact"}`}
        onClick={open ? onSelect : undefined}
        title={open && !showButtons ? "Click to review this change" : undefined}
      >
        <span className={`note-state state-${line.state}`}>
          {blocked ? "Blocked by the fact check" : STATE_TEXT[line.state]}
          {line.override_at && " · check overridden"}
        </span>
        {open && line.reason && <p className="note-reason">{line.reason}</p>}
        {blocked && shortProblems(line.check.problems).map((problem) => (
          <p key={problem} className="note-problem" title={line.check.problems.join(" ")}>{problem}</p>
        ))}
        {showButtons && blocked && line.check.found_in.length > 0 && (
          <div className="note-hints">
            <span className="note-hints-label">True elsewhere in your facts?</span>
            {line.check.found_in.map((hint) => (
              <div key={hint.key} className="note-hint">
                <span><strong>{hint.label}</strong> has {hint.covers.join(", ")}</span>
                <button onClick={() => void onAct("add_source", hint.key)}>Add as source</button>
              </div>
            ))}
          </div>
        )}
        {line.check.flags.length > 0 && <p className="note-flag">{line.check.flags.join("; ")}</p>}

        {!editing && showButtons && (
          <div className="note-actions">
            {line.state !== "accepted" && line.state !== "edited" && !blocked && (
              <button
                className="accept"
                onClick={() => void onAct("accept")}
              >
                {line.state === "rejected" ? "Use suggestion" : "Accept"}
              </button>
            )}
            {line.state !== "rejected" && <button onClick={() => void onAct("reject")}>Keep original</button>}
            <button className="quiet" onClick={() => { setDraft(line.text); setEditing(true); }}>Edit</button>
            {blocked && <button className="override" onClick={() => void onAct("override")}>Override</button>}
          </div>
        )}
      </aside>
    </div>
  );
}


/**
 * "Keep this": a bullet with a pin is never cut when the CV is trimmed to two pages. Only job and project
 * bullets can be cut, so only they get one. It sits in the margin and shows on hover or focus.
 */
function PinButton({ line, onAct }: { line: CVLine; onAct: (action: LineAction) => Promise<void> }) {
  if (line.section !== "experience" && line.section !== "projects") return null;
  const pinned = Boolean(line.pinned);
  return (
    <button
      className={`pin-toggle quiet ${pinned ? "pinned" : ""}`}
      aria-pressed={pinned}
      title={pinned ? "This bullet is always kept when the CV is trimmed to two pages. Click to unpin." : "Keep this bullet when the CV is trimmed to two pages"}
      onClick={() => void onAct(pinned ? "unpin" : "pin")}
    >
      {pinned ? "Kept" : "Keep"}
    </button>
  );
}

/** A bullet you added back yourself: your facts' own words, so there is nothing to review. */
function AddedLine({ line, onRemove }: { line: CVLine; onRemove: () => void }) {
  return (
    <div className="sheet-row">
      <p id={`line-${line.id}`} className="paper line uses-new added">{line.text}</p>
      <aside className="note">
        <span className="note-state state-accepted">Added back by you</span>
        <div className="note-actions">
          <button onClick={onRemove}>Remove</button>
        </div>
      </aside>
    </div>
  );
}

/**
 * Bullets in your Master CV that Claude didn't use for this job. Add back puts one in,
 * as written in your facts, after the other bullets of its job or project.
 * Ones that show you building or coding come first: your rules say to keep those.
 */
function LeftOutList({ items, onAdd }: { items: LeftOut[]; onAdd: (key: string) => void }) {
  // Whole projects missing from the CV first, then bullets that show coding, then the rest.
  const rank = (item: LeftOut) => (item.owner_in_cv ? 0 : 2) + (item.shows_build ? 1 : 0);
  const sorted = [...items].sort((a, b) => rank(b) - rank(a));
  const building = items.filter((item) => item.shows_build).length;
  const missingProjects = [...new Set(items.filter((item) => !item.owner_in_cv).map((item) => item.owner))];
  return (
    <details className="left-out" open={building > 0 || missingProjects.length > 0}>
      <summary>
        Not in this CV <span className="count">{items.length}</span>
        {missingProjects.length > 0 && (
          <span className="caution-text small"> · missing projects: {missingProjects.join(", ")}</span>
        )}
        {building > 0 && <span className="caution-text small"> · {building} show coding you did</span>}
      </summary>
      <p className="muted small">Add back puts a bullet in as written in your Master CV. A missing project is added at the end of Projects; move it with Project order.</p>
      <ul>
        {sorted.map((item) => (
          <li key={item.key}>
            <span>
              <span className="muted small">{item.owner}</span>
              <span className="left-out-text">{item.text}</span>
            </span>
            <span className="left-out-actions">
              {!item.owner_in_cv && <span className="chip closing-soon">project not in CV</span>}
              {item.shows_build && <span className="chip fresh-new">built</span>}
              <button onClick={() => onAdd(item.key)}>Add back</button>
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** The projects in the order the PDF prints them, with up and down buttons. */
function ProjectOrder({ projects, onMove }: {
  projects: { key: string; name: string }[];
  onMove: (key: string, direction: "up" | "down") => void;
}) {
  return (
    <details className="left-out">
      <summary>Project order</summary>
      <ol className="project-order">
        {projects.map((project, index) => (
          <li key={project.key}>
            <span>{project.name}</span>
            <span className="left-out-actions">
              <button className="quiet" disabled={index === 0} onClick={() => onMove(project.key, "up")} aria-label={`Move ${project.name} up`}>↑</button>
              <button className="quiet" disabled={index === projects.length - 1} onClick={() => onMove(project.key, "down")} aria-label={`Move ${project.name} down`}>↓</button>
            </span>
          </li>
        ))}
      </ol>
    </details>
  );
}

/**
 * Places the margin notes. Each note starts level with its line (CSS, top: 0 inside
 * the line's row). Here we only push a note down when it would overlap the note above
 * it, and add space under the page if the last note hangs below it. Nothing here
 * moves a line of the CV, so the page never gets gaps.
 */
function useNoteLayout(sheetRef: React.RefObject<HTMLDivElement | null>, dependsOn: unknown) {
  useLayoutEffect(() => {
    const sheet = sheetRef.current;
    if (!sheet) return;
    const GAP = 6;

    function place() {
      if (!sheet) return;
      const notes = Array.from(sheet.querySelectorAll<HTMLElement>(".note"));
      // Start from the natural position, then read everything, then write.
      sheet.style.marginBottom = "";
      for (const note of notes) note.style.transform = "";
      const rects = notes.map((note) => note.getBoundingClientRect());
      let bottom = -Infinity;
      notes.forEach((note, index) => {
        const rect = rects[index]!;
        const push = Math.max(0, bottom + GAP - rect.top);
        if (push > 0) note.style.transform = `translateY(${push}px)`;
        bottom = rect.top + push + rect.height;
      });
      const overhang = bottom - sheet.getBoundingClientRect().bottom;
      if (overhang > 0) sheet.style.marginBottom = `${Math.ceil(overhang) + GAP}px`;
    }

    place();
    // Re-place when the page or a note changes size (window resize, a note opening, fonts loading).
    const observer = new ResizeObserver(place);
    observer.observe(sheet);
    sheet.querySelectorAll(".note").forEach((note) => observer.observe(note));
    return () => observer.disconnect();
  }, [sheetRef, dependsOn]);
}
