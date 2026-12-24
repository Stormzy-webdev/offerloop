import { useEffect, useMemo, useState } from "react";
import { VersionHistory } from "./VersionHistory";
import { api, type Contact, type Fact, type FactKind, type FactVersion } from "../api/client";
import "./MasterCV.css";

/**
 * Master CV: view and edit the facts every tailored CV is built from.
 *
 * Edits stay in this screen until "Save new version" is pressed. Saving
 * stores a complete new version on the backend; old versions never change,
 * so a tailored CV can always be traced to the exact facts it used.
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

type Message = { tone: "ok" | "error"; text: string } | null;

export function MasterCV() {
  const [version, setVersion] = useState<FactVersion | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [contact, setContact] = useState<Contact | null>(null);
  const [savedContact, setSavedContact] = useState<string>("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [message, setMessage] = useState<Message>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    Promise.all([api.getFacts(), api.getContact()])
      .then(([factsResponse, contactResponse]) => {
        setVersion(factsResponse.version);
        setFacts(factsResponse.version?.facts ?? []);
        setContact(contactResponse);
        setSavedContact(JSON.stringify(contactResponse));
      })
      .catch((error: unknown) => setLoadError(error instanceof Error ? error.message : String(error)));
  }, []);

  const factsDirty = useMemo(
    () => JSON.stringify(facts) !== JSON.stringify(version?.facts ?? []),
    [facts, version],
  );
  const contactDirty = contact !== null && JSON.stringify(contact) !== savedContact;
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

  async function saveFacts() {
    setSaving(true);
    setMessage(null);
    try {
      const saved = await api.saveFacts(facts, "Edited on the Master CV screen");
      const isNew = saved.id !== version?.id;
      setVersion(saved);
      setFacts(saved.facts);
      setMessage({ tone: "ok", text: isNew ? `Saved as version ${saved.id}.` : "No changes to save." });
    } catch (error) {
      setMessage({ tone: "error", text: error instanceof Error ? error.message : String(error) });
    } finally {
      setSaving(false);
    }
  }

  async function saveContact() {
    if (!contact) return;
    try {
      const saved = await api.saveContact(contact);
      setContact(saved);
      setSavedContact(JSON.stringify(saved));
      setMessage({ tone: "ok", text: "Contact details saved." });
    } catch (error) {
      setMessage({ tone: "error", text: error instanceof Error ? error.message : String(error) });
    }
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
          <button className="primary" onClick={saveFacts} disabled={!factsDirty || saving}>
            {saving ? "Saving…" : "Save new version"}
          </button>
        </div>
      </div>

      <section aria-labelledby="contact-heading" className="mcv-section mcv-card">
        <h2 id="contact-heading">Contact details</h2>
        <div className="contact-grid">
          {CONTACT_FIELDS.map(({ field, label }) => (
            <label key={field}>
              {label}
              <input value={contact[field]} onChange={(e) => setContact({ ...contact, [field]: e.target.value })} />
            </label>
          ))}
        </div>
        <button onClick={saveContact} disabled={!contactDirty}>
          Save contact details
        </button>
      </section>

      <VersionHistory
        currentId={version?.id}
        canRestore={!factsDirty}
        onRestored={(restored) => {
          setVersion(restored);
          setFacts(restored.facts);
          setMessage({ tone: "ok", text: `Restored. Saved as version ${restored.id}.` });
        }}
      />

      {SECTIONS.map((section) => {
        const topLevel = facts.filter((f) => f.kind === section.kind && f.parent === null);
        return (
          <section key={section.kind} aria-labelledby={`h-${section.kind}`} className="mcv-section">
            <h2 id={`h-${section.kind}`}>{section.title}</h2>
            {topLevel.length === 0 && <p className="muted">Nothing here yet.</p>}
            {topLevel.map((fact) => (
              <FactCard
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
                className="quiet"
                onClick={() => add(emptyFact(newKey(`${section.keyPrefix}.new`, facts), section.kind))}
              >
                + {section.addLabel}
              </button>
            )}
          </section>
        );
      })}
    </div>
  );
}

interface FactCardProps {
  fact: Fact;
  childrenOf: (key: string) => Fact[];
  onChange: (key: string, patch: Partial<Fact>) => void;
  onRemove: (key: string) => void;
  onAddBullet: (parentKey: string) => void;
}

/** Bullets under a fact, sub-bullets included. */
function countBullets(key: string, childrenOf: (key: string) => Fact[]): number {
  return childrenOf(key).reduce((sum, child) => sum + 1 + countBullets(child.key, childrenOf), 0);
}

/** One top-level fact with its bullets. */
function FactCard({ fact, childrenOf, onChange, onRemove, onAddBullet }: FactCardProps) {
  const set = (patch: Partial<Fact>) => onChange(fact.key, patch);
  const hasBullets = fact.kind === "job" || fact.kind === "project" || fact.kind === "education";
  // Jobs, projects and education fold to one line, so the page isn't one long
  // form. A proposed fact starts open: it needs a decision.
  const [open, setOpen] = useState(!hasBullets || fact.proposed);
  const bulletCount = hasBullets ? countBullets(fact.key, childrenOf) : 0;

  if (!open) {
    return (
      <article className="fact-card folded" aria-label={describe(fact)}>
        <button className="fold-toggle" onClick={() => setOpen(true)} aria-expanded={false}>
          <span className="fold-title">{describe(fact)}</span>
          <span className="muted small">
            {bulletCount} {bulletCount === 1 ? "bullet" : "bullets"}
          </span>
          <span className="fold-action small">Edit</span>
        </button>
      </article>
    );
  }

  return (
    <article className={`fact-card${fact.proposed ? " proposed" : ""}`} aria-label={describe(fact)}>
      {hasBullets && (
        <button className="quiet fold-close small" onClick={() => setOpen(false)} aria-expanded={true}>
          Fold
        </button>
      )}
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
        {fact.kind !== "profile" && (
          <button
            className="quiet"
            onClick={() => {
              if (window.confirm(`Remove "${describe(fact)}" and everything under it?`)) onRemove(fact.key);
            }}
          >
            Remove
          </button>
        )}
      </div>
    </article>
  );
}

function BulletList({
  parentKey,
  childrenOf,
  onChange,
  onRemove,
  onAddBullet,
}: Omit<FactCardProps, "fact"> & { parentKey: string }) {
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
