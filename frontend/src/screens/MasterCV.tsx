import { useEffect, useMemo, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { VersionHistory } from "./VersionHistory";
import { api, type Contact, type Fact, type FactKind, type FactVersion, type QuestionBoard } from "../api/client";
import { QuestionItem } from "../components/QuestionItem";
import "./MasterCV.css";

/**
 * Master CV: the facts every tailored CV is built from, shown as the CV page.
 *
 * Click a block to edit it in place; Esc or Done folds it back. Edits stay in this screen until
 * "Save new version" is pressed. Saving stores a complete new version on the backend; old versions
 * never change, so a tailored CV can always be traced to the exact facts it used.
 */

interface SectionDef {
  kind: FactKind;
  title: string;
  keyPrefix: string;
  addLabel?: string;
}

const SECTIONS: SectionDef[] = [
  { kind: "profile", title: "Profile", keyPrefix: "profile" },
  { kind: "skill", title: "Skills", keyPrefix: "skill", addLabel: "Add skill group" },
  { kind: "job", title: "Experience", keyPrefix: "job", addLabel: "Add job" },
  { kind: "project", title: "Projects", keyPrefix: "proj", addLabel: "Add project" },
  { kind: "education", title: "Education", keyPrefix: "edu", addLabel: "Add qualification" },
  { kind: "extra", title: "Additional", keyPrefix: "extra", addLabel: "Add item" },
];

const CONTACT_FIELDS: { field: keyof Contact; label: string }[] = [
  { field: "name", label: "Name" },
  { field: "headline", label: "Headline" },
  { field: "email", label: "Email" },
  { field: "phone", label: "Phone" },
  { field: "location", label: "Location" },
  { field: "linkedin", label: "LinkedIn" },
  { field: "github", label: "GitHub" },
  { field: "portfolio", label: "Portfolio" },
];

function emptyFact(key: string, kind: FactKind, parent: string | null = null): Fact {
  return {
    key, kind, parent, proposed: false, text: "", label: "", items: [], title: "", employer: "",
    institution: "", name: "", stack: [], link: "", note: "", start: "", end: "",
  };
}

/** A key that isn't used yet: base.1, base.2, ... Keys never change once made. */
function newKey(base: string, facts: Fact[]): string {
  const used = new Set(facts.map((f) => f.key));
  let n = 1;
  while (used.has(`${base}${n}`)) n += 1;
  return `${base}${n}`;
}

/** A fact plus everything nested under it (bullets, sub-bullets). */
function withDescendants(key: string, facts: Fact[]): Set<string> {
  const keys = new Set([key]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const f of facts) {
      if (f.parent && keys.has(f.parent) && !keys.has(f.key)) {
        keys.add(f.key);
        grew = true;
      }
    }
  }
  return keys;
}

/** How many facts were added, removed or changed since the saved version. */
function countChanges(facts: Fact[], saved: Fact[]): number {
  const before = new Map(saved.map((f) => [f.key, JSON.stringify(f)]));
  const now = new Set(facts.map((f) => f.key));
  let changes = 0;
  for (const fact of facts) if (before.get(fact.key) !== JSON.stringify(fact)) changes += 1;
  for (const key of before.keys()) if (!now.has(key)) changes += 1;
  return changes;
}

type Message = { tone: "ok" | "error"; text: string } | null;

export function MasterCV() {
  const [version, setVersion] = useState<FactVersion | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [contact, setContact] = useState<Contact | null>(null);
  const [savedContact, setSavedContact] = useState<string>("");
  const [board, setBoard] = useState<QuestionBoard>({ open: [], answered: {} });
  const [loadError, setLoadError] = useState<string | null>(null);
  const [message, setMessage] = useState<Message>(null);
  const [saving, setSaving] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);

  useEffect(() => {
    Promise.all([api.getFacts(), api.getContact()])
      .then(([factsResponse, contactResponse]) => {
        setVersion(factsResponse.version);
        setFacts(factsResponse.version?.facts ?? []);
        setContact(contactResponse);
        setSavedContact(JSON.stringify(contactResponse));
      })
      .catch((error: unknown) => setLoadError(error instanceof Error ? error.message : String(error)));
    // Extra help, so the page still works without it.
    api.getQuestionBoard().then(setBoard).catch(() => undefined);
  }, []);

  const factChanges = useMemo(() => countChanges(facts, version?.facts ?? []), [facts, version]);
  const factsDirty = factChanges > 0;
  const contactDirty = contact !== null && JSON.stringify(contact) !== savedContact;
  const changeCount = factChanges + (contactDirty ? 1 : 0);
  const proposedCount = facts.filter((f) => f.proposed).length;

  // Warn before closing the window with unsaved edits.
  useEffect(() => {
    if (!factsDirty && !contactDirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [factsDirty, contactDirty]);

  const update = (key: string, patch: Partial<Fact>) =>
    setFacts((all) => all.map((f) => (f.key === key ? { ...f, ...patch } : f)));

  const remove = (key: string) => {
    const doomed = withDescendants(key, facts);
    setFacts((all) => all.filter((f) => !doomed.has(f.key)));
  };

  const add = (fact: Fact) => setFacts((all) => [...all, fact]);

  async function saveAll() {
    setSaving(true);
    setMessage(null);
    try {
      if (contact && contactDirty) {
        const saved = await api.saveContact(contact);
        setContact(saved);
        setSavedContact(JSON.stringify(saved));
      }
      if (factsDirty) {
        const saved = await api.saveFacts(facts, "Edited on the Master CV screen");
        setVersion(saved);
        setFacts(saved.facts);
        void refreshBoard(); // which answers still need detail
        setMessage({ tone: "ok", text: saved.id !== version?.id ? `Saved as version ${saved.id}.` : "No changes to save." });
      } else {
        setMessage({ tone: "ok", text: "Contact details saved." });
      }
    } catch (error) {
      setMessage({ tone: "error", text: error instanceof Error ? error.message : String(error) });
    } finally {
      setSaving(false);
    }
  }

  const refreshBoard = () => api.getQuestionBoard().then(setBoard).catch(() => undefined);

  /**
   * An answer is saved on the backend as its own new version: load that one. If something was edited
   * while it was saving, keep the edits and only add the new fact.
   */
  async function afterAnswer() {
    const before = version?.facts ?? [];
    const latest = (await api.getFacts()).version;
    const saved = latest?.facts ?? [];
    const known = new Set(before.map((f) => f.key));
    setVersion(latest);
    setFacts((now) => (countChanges(now, before) === 0 ? saved : [...now, ...saved.filter((f) => !known.has(f.key))]));
    await refreshBoard();
  }

  function discard() {
    if (!window.confirm(`Throw away ${changeCount} unsaved ${changeCount === 1 ? "change" : "changes"}?`)) return;
    setFacts(version?.facts ?? []);
    if (savedContact) setContact(JSON.parse(savedContact) as Contact);
    setMessage(null);
  }

  if (loadError) return <p role="alert">Couldn't load your master CV: {loadError}</p>;
  if (!contact) return <p className="muted">Loading your master CV…</p>;

  const children = (parentKey: string) => facts.filter((f) => f.parent === parentKey);

  return (
    <div className="master-cv">
      <div className="mcv-header">
        <div>
          <h1>Master CV</h1>
          <p className="muted">
            {version ? `Version ${version.id} · ${facts.length} facts` : "No facts yet."}
            {proposedCount > 0 && ` · ${proposedCount} waiting for your approval`}
          </p>
        </div>
        <div className="mcv-actions">
          {message && (
            <span role="status" className={message.tone === "error" ? "msg-error" : "msg-ok"}>
              {message.text}
            </span>
          )}
          <button onClick={() => setHistoryOpen(true)}>History</button>
        </div>
      </div>

      <ContactCard contact={contact} onChange={setContact} />

      <OpenQuestions questions={board.open} blocked={factsDirty} onAnswered={afterAnswer} />
      <Answers facts={facts.filter((f) => f.key in board.answered)} answered={board.answered} onChange={update} onRemove={remove} />

      <div className="mcv-paper">
        {SECTIONS.map((section) => {
          const topLevel = facts.filter((f) => f.kind === section.kind && f.parent === null && !(f.key in board.answered));
          return (
            <section key={section.kind} aria-labelledby={`h-${section.kind}`}>
              <h2 id={`h-${section.kind}`} className="mcv-heading">{section.title}</h2>
              {topLevel.length === 0 && <p className="mcv-empty">Nothing here yet.</p>}
              {topLevel.map((fact) => (
                <FactBlock
                  key={fact.key}
                  fact={fact}
                  childrenOf={children}
                  onChange={update}
                  onRemove={remove}
                  onAddBullet={(parentKey) => add(emptyFact(newKey(`${parentKey}.b`, facts), "bullet", parentKey))}
                />
              ))}
              {section.addLabel && (
                <button
                  className="quiet mcv-add"
                  onClick={() => add(emptyFact(newKey(`${section.keyPrefix}.new`, facts), section.kind))}
                >
                  + {section.addLabel}
                </button>
              )}
            </section>
          );
        })}
      </div>

      {changeCount > 0 && (
        <div className="mcv-bar" role="region" aria-label="Unsaved changes">
          <span>{changeCount} unsaved {changeCount === 1 ? "change" : "changes"}</span>
          <span className="mcv-bar-actions">
            <button className="quiet" onClick={discard} disabled={saving}>Discard</button>
            <button className="primary" onClick={saveAll} disabled={saving}>
              {saving ? "Saving…" : "Save new version"}
            </button>
          </span>
        </div>
      )}

      {historyOpen && (
        <VersionHistory
          currentId={version?.id}
          canRestore={changeCount === 0}
          onClose={() => setHistoryOpen(false)}
          onRestored={(restored) => {
            setVersion(restored);
            setFacts(restored.facts);
            void refreshBoard();
            setHistoryOpen(false);
            setMessage({ tone: "ok", text: `Restored. Saved as version ${restored.id}.` });
          }}
        />
      )}
    </div>
  );
}

const FIRST_QUESTIONS = 5;

/** Claude's questions from every job, most asked first. One answer covers the reworded versions too. */
function OpenQuestions({ questions, blocked, onAnswered }: {
  questions: QuestionBoard["open"];
  blocked: boolean; // unsaved edits: an answer saves a new version, which would clash with them
  onAnswered: () => Promise<void>;
}) {
  const [all, setAll] = useState(false);
  if (questions.length === 0) return null;
  const shown = all ? questions : questions.slice(0, FIRST_QUESTIONS);
  return (
    <details className="mcv-card mcv-fold">
      <summary>
        <h2>Do you have these?</h2>
        <span className="count num">{questions.length}</span>
      </summary>
      {blocked && <p className="muted">Save or discard your changes first.</p>}
      {/* Disabled, not removed: a half-typed answer stays where it is. */}
      <fieldset className="mcv-questions" disabled={blocked}>
        <ul className="questions">
          {shown.map((question) => <QuestionItem key={question.id} question={question} onAnswered={onAnswered} />)}
        </ul>
        {questions.length > shown.length && <button className="quiet" onClick={() => setAll(true)}>Show all {questions.length}</button>}
      </fieldset>
    </details>
  );
}

/**
 * Facts saved as answers to Claude's questions. They're kept off the page because they aren't CV lines
 * yet. Each shows its question, and the ones that only say "Yes" come first.
 */
function Answers({ facts, answered, onChange, onRemove }: {
  facts: Fact[];
  answered: QuestionBoard["answered"];
  onChange: (key: string, patch: Partial<Fact>) => void;
  onRemove: (key: string) => void;
}) {
  if (facts.length === 0) return null;
  const isThin = (fact: Fact) => answered[fact.key]?.thin ?? false;
  const thin = facts.filter(isThin);
  return (
    <details className="mcv-card mcv-fold">
      <summary>
        <h2>Your answers</h2>
        <span className="count num">{facts.length}</span>
        {thin.length > 0 && <span className="mcv-thin" title="A plain yes can't go on a CV. Say what you did.">Needs detail: {thin.length}</span>}
      </summary>
      <ul className="mcv-answers">
        {[...thin, ...facts.filter((fact) => !isThin(fact))].map((fact) => (
          <li key={fact.key}>
            <label>
              {answered[fact.key]?.question}
              <textarea rows={2} value={fact.text} onChange={(event) => onChange(fact.key, { text: event.target.value })} />
            </label>
            <button className="quiet" aria-label={`Remove the answer to: ${answered[fact.key]?.question}`} onClick={() => onRemove(fact.key)}>
              Remove
            </button>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Contact details sit above the page: they're printed by the template, not edited as paper. */
function ContactCard({ contact, onChange }: { contact: Contact; onChange: (next: Contact) => void }) {
  const [editing, setEditing] = useState(false);
  const line = [contact.email, contact.phone, contact.location].filter(Boolean).join(" · ");
  return (
    <section aria-labelledby="contact-heading" className="mcv-card">
      <div className="mcv-card-head">
        <div>
          <h2 id="contact-heading">{contact.name || "Contact details"}</h2>
          {!editing && (
            <p className="muted small">{[contact.headline, line].filter(Boolean).join(" · ") || "Nothing added yet."}</p>
          )}
        </div>
        <button className="quiet" aria-expanded={editing} onClick={() => setEditing(!editing)}>
          {editing ? "Done" : "Edit"}
        </button>
      </div>
      {editing && (
        <div className="contact-grid">
          {CONTACT_FIELDS.map(({ field, label }) => (
            <label key={field}>
              {label}
              <input value={contact[field]} onChange={(e) => onChange({ ...contact, [field]: e.target.value })} />
            </label>
          ))}
        </div>
      )}
    </section>
  );
}

interface FactBlockProps {
  fact: Fact;
  childrenOf: (key: string) => Fact[];
  onChange: (key: string, patch: Partial<Fact>) => void;
  onRemove: (key: string) => void;
  onAddBullet: (parentKey: string) => void;
}

/** A fact with nothing filled in yet (just added): it opens straight into editing. */
function isBlank(fact: Fact): boolean {
  return !(fact.text || fact.label || fact.title || fact.employer || fact.institution || fact.name || fact.items.length || fact.stack.length);
}

/** One top-level fact on the page. Click to edit it where it is. */
function FactBlock({ fact, childrenOf, onChange, onRemove, onAddBullet }: FactBlockProps) {
  const set = (patch: Partial<Fact>) => onChange(fact.key, patch);
  // A proposed fact starts open: it needs a decision.
  const [editing, setEditing] = useState(fact.proposed || isBlank(fact));
  const hasBullets = fact.kind === "job" || fact.kind === "project" || fact.kind === "education";

  if (!editing) {
    const open = () => setEditing(true);
    return (
      <div
        className="mcv-block"
        role="button"
        tabIndex={0}
        aria-label={`Edit ${describe(fact)}`}
        onClick={open}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            open();
          }
        }}
      >
        <FactView fact={fact} childrenOf={childrenOf} />
        <code className="fact-key" title="Stable ID that tailored CV lines point to">{fact.key}</code>
      </div>
    );
  }

  // Esc folds the block back to the page (not while typing in the middle of an IME composition).
  const onKeyDown = (event: ReactKeyboardEvent) => {
    if (event.key === "Escape" && !event.nativeEvent.isComposing) {
      event.stopPropagation();
      setEditing(false);
    }
  };

  return (
    <article className={`mcv-block editing${fact.proposed ? " proposed" : ""}`} aria-label={describe(fact)} onKeyDown={onKeyDown}>
      {fact.proposed && (
        <div className="proposed-bar">
          <span>Proposed: not used for tailoring until you approve it.</span>
          <span>
            <button onClick={() => set({ proposed: false })}>Approve</button>{" "}
            <button className="quiet" onClick={() => onRemove(fact.key)}>
              Discard
            </button>
          </span>
        </div>
      )}

      <FactFields fact={fact} set={set} />

      {hasBullets && (
        <BulletList parentKey={fact.key} childrenOf={childrenOf} onChange={onChange} onRemove={onRemove} onAddBullet={onAddBullet} />
      )}

      <div className="fact-footer">
        <code className="fact-key" title="Stable ID that tailored CV lines point to">
          {fact.key}
        </code>
        <span>
          {fact.kind !== "profile" && (
            <button
              className="quiet"
              onClick={() => {
                if (window.confirm(`Remove "${describe(fact)}" and everything under it?`)) onRemove(fact.key);
              }}
            >
              Remove
            </button>
          )}{" "}
          <button className="quiet" onClick={() => setEditing(false)}>Done</button>
        </span>
      </div>
    </article>
  );
}

/** A fact as it prints on the CV. */
function FactView({ fact, childrenOf }: { fact: Fact; childrenOf: (key: string) => Fact[] }) {
  const dates = [fact.start, fact.end].filter(Boolean).join(" – ");
  const bullets = <ViewBullets parentKey={fact.key} childrenOf={childrenOf} />;
  switch (fact.kind) {
    case "profile":
      return <p className="p-text">{fact.text || <span className="mcv-empty">Empty</span>}</p>;
    case "skill":
      return (
        <p className="p-text">
          <strong>{fact.label || "Skills"}:</strong> {fact.items.join(", ")}
        </p>
      );
    case "job":
      return (
        <>
          <div className="p-row">
            <span><strong>{fact.title || "Job title"}</strong>{fact.employer && ` · ${fact.employer}`}</span>
            <span className="p-dates">{dates}</span>
          </div>
          {bullets}
        </>
      );
    case "project":
      return (
        <>
          <div className="p-row">
            <span><strong>{fact.name || "Project name"}</strong>{fact.note && ` (${fact.note})`}</span>
            <span className="p-dates">{fact.link || "no link"}</span>
          </div>
          {fact.stack.length > 0 && <p className="p-stack">{fact.stack.join(", ")}</p>}
          {bullets}
        </>
      );
    case "education":
      return (
        <>
          <div className="p-row">
            <span><strong>{fact.title || "Qualification"}</strong>{fact.institution && ` · ${fact.institution}`}</span>
            <span className="p-dates">{dates}</span>
          </div>
          {bullets}
        </>
      );
    case "extra":
      return (
        <p className="p-text">
          <strong>{fact.label || "Item"}:</strong> {fact.text}
        </p>
      );
    case "bullet":
      return null;
  }
}

function ViewBullets({ parentKey, childrenOf }: { parentKey: string; childrenOf: (key: string) => Fact[] }) {
  const bullets = childrenOf(parentKey);
  if (bullets.length === 0) return null;
  return (
    <ul className="p-bullets">
      {bullets.map((bullet) => (
        <li key={bullet.key}>
          {bullet.text || <span className="mcv-empty">Empty bullet</span>}
          <ViewBullets parentKey={bullet.key} childrenOf={childrenOf} />
        </li>
      ))}
    </ul>
  );
}

function BulletList({
  parentKey,
  childrenOf,
  onChange,
  onRemove,
  onAddBullet,
}: Omit<FactBlockProps, "fact"> & { parentKey: string }) {
  const bullets = childrenOf(parentKey);
  return (
    <div className="bullets">
      <ul>
        {bullets.map((bullet) => (
          <li key={bullet.key}>
            <div className="bullet-row">
              <textarea
                aria-label={`Bullet ${bullet.key}`}
                rows={2}
                value={bullet.text}
                onChange={(e) => onChange(bullet.key, { text: e.target.value })}
              />
              <button className="quiet" aria-label={`Remove bullet ${bullet.key}`} onClick={() => onRemove(bullet.key)}>
                ✕
              </button>
            </div>
            {/* Sub-points under a bullet, e.g. the parts of one larger project. */}
            {childrenOf(bullet.key).length > 0 && (
              <BulletList parentKey={bullet.key} childrenOf={childrenOf} onChange={onChange} onRemove={onRemove} onAddBullet={onAddBullet} />
            )}
          </li>
        ))}
      </ul>
      <button className="quiet" onClick={() => onAddBullet(parentKey)}>
        + Add bullet
      </button>
    </div>
  );
}

/** The editable fields for each kind of fact. */
function FactFields({ fact, set }: { fact: Fact; set: (patch: Partial<Fact>) => void }) {
  const text = (field: "text" | "label" | "title" | "employer" | "institution" | "name" | "link" | "note" | "start" | "end", label: string) => (
    <label>
      {label}
      <input value={fact[field]} onChange={(e) => set({ [field]: e.target.value })} />
    </label>
  );

  switch (fact.kind) {
    case "profile":
      return (
        <label>
          Profile paragraph
          <textarea rows={5} value={fact.text} onChange={(e) => set({ text: e.target.value })} />
        </label>
      );
    case "skill":
      return (
        <div className="field-grid skill-grid">
          {text("label", "Group")}
          <ListField label="Skills (comma-separated)" value={fact.items} onCommit={(items) => set({ items })} />
        </div>
      );
    case "job":
      return (
        <div className="field-grid">
          {text("title", "Job title")}
          {text("employer", "Employer")}
          {text("start", "Start")}
          {text("end", "End")}
        </div>
      );
    case "project":
      return (
        <div className="field-grid">
          {text("name", "Project name")}
          {text("note", "Note (e.g. In progress)")}
          <ListField label="Stack (comma-separated)" value={fact.stack} onCommit={(stack) => set({ stack })} />
          {text("link", "Link")}
          {!fact.link && <p className="hint">No link stored: tailored CVs will flag this project.</p>}
        </div>
      );
    case "education":
      return (
        <div className="field-grid">
          {text("title", "Qualification")}
          {text("institution", "Institution")}
          {text("start", "Start")}
          {text("end", "End")}
        </div>
      );
    case "extra":
      return (
        <div className="field-grid">
          {text("label", "Label")}
          {text("text", "Value")}
        </div>
      );
    case "bullet":
      return null; // bullets are edited inside their parent's list
  }
}

/**
 * A comma-separated list. It keeps the raw text while you type and only
 * splits it into items when you leave the field, so typing "React, " isn't
 * cut short mid-word.
 */
function ListField({ label, value, onCommit }: { label: string; value: string[]; onCommit: (items: string[]) => void }) {
  const [raw, setRaw] = useState(value.join(", "));
  useEffect(() => setRaw(value.join(", ")), [value]);
  return (
    <label className="span-2">
      {label}
      <input
        value={raw}
        onChange={(e) => setRaw(e.target.value)}
        onBlur={() => onCommit(raw.split(",").map((s) => s.trim()).filter(Boolean))}
      />
    </label>
  );
}

function describe(fact: Fact): string {
  // "Junior Developer · Lantern Logistics", "Diploma in IT · Coastal College", or just the name.
  const place = fact.employer || fact.institution;
  const main = fact.name || fact.title || fact.label || fact.key;
  return place ? `${main} · ${place}` : main;
}
