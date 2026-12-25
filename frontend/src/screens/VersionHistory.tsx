import { useEffect, useRef, useState } from "react";
import { api, type FactVersion, type FactVersionSummary } from "../api/client";
import { DEMO } from "../api/demoMode";
import "../components/AnswerDrawer.css"; // the drawer look is shared with the answer bank

/**
 * Every saved version of your Master CV, newest first, in a drawer. "What changed" compares a
 * version with the one before it. Restore saves an old version again as the newest one: nothing is
 * ever deleted, so you can undo a restore the same way.
 */
export function VersionHistory({ currentId, canRestore, onRestored, onClose }: {
  currentId: number | undefined;
  canRestore: boolean;
  onRestored: (version: FactVersion) => void;
  onClose: () => void;
}) {
  const [versions, setVersions] = useState<FactVersionSummary[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [changes, setChanges] = useState<string[]>([]);
  const [error, setError] = useState("");
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    api.getFactVersions().then(setVersions).catch(() => setError("Couldn't load the versions."));
  }, [currentId]);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function toggle(id: number) {
    if (open === id) return setOpen(null);
    setOpen(id);
    setChanges([]);
    setChanges(await api.getVersionChanges(id).catch(() => ["Couldn't load the changes."]));
  }

  async function restore(id: number) {
    setError("");
    try {
      onRestored(await api.restoreVersion(id));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't restore that version.");
    }
  }

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Version history" onClick={(event) => event.stopPropagation()}>
        <header className="drawer-head">
          <h2>History</h2>
          <button className="quiet" ref={closeRef} onClick={onClose}>Close</button>
        </header>
        {error && <p className="error-text" role="alert">{error}</p>}
        {versions === null && !error && <p className="muted">Loading…</p>}
        {versions !== null && versions.length < 2 && <p className="muted">Only one version so far.</p>}
        <ol className="version-list">
          {(versions ?? []).map((version) => (
            <li key={version.id}>
              <div className="version-row">
                <span>
                  <strong>Version {version.id}</strong>
                  {version.id === currentId && <span className="chip fresh-new"> current</span>}
                  <span className="muted small">
                    {" "}· {new Date(version.created_at).toLocaleDateString("en-ZA", { day: "numeric", month: "short" })} · {version.fact_count} facts
                    {version.note && ` · ${version.note}`}
                  </span>
                </span>
                <span className="version-actions">
                  <button className="quiet" aria-expanded={open === version.id} onClick={() => void toggle(version.id)}>What changed</button>
                  {!DEMO && version.id !== currentId && (
                    <button
                      disabled={!canRestore}
                      onClick={() => void restore(version.id)}
                      title={canRestore ? "Save this version again as the newest" : "Save or discard your edits first"}
                    >
                      Restore
                    </button>
                  )}
                </span>
              </div>
              {open === version.id && (
                <ul className="version-changes small">
                  {changes.map((line) => <li key={line}>{line}</li>)}
                </ul>
              )}
            </li>
          ))}
        </ol>
      </aside>
    </div>
  );
}
