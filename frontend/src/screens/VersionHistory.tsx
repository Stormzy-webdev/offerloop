import { useEffect, useState } from "react";
import { api, type FactVersion, type FactVersionSummary } from "../api/client";

/**
 * Every saved version of your Master CV, newest first. "What changed" compares a version with
 * the one before it. Restore saves an old version again as the newest one: nothing is ever
 * deleted, so you can undo a restore the same way.
 */
export function VersionHistory({ currentId, canRestore, onRestored }: {
  currentId: number | undefined;
  canRestore: boolean;
  onRestored: (version: FactVersion) => void;
}) {
  const [versions, setVersions] = useState<FactVersionSummary[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  const [changes, setChanges] = useState<string[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getFactVersions().then(setVersions).catch(() => undefined);
  }, [currentId]);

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

  if (versions.length < 2) return null;
  return (
    <section aria-labelledby="versions-heading" className="mcv-section mcv-card">
      <h2 id="versions-heading">Version history</h2>
      {error && <p className="error-text" role="alert">{error}</p>}
      <ol className="version-list">
        {versions.map((version) => (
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
                {version.id !== currentId && (
                  <button
                    disabled={!canRestore}
                    onClick={() => void restore(version.id)}
                    title={canRestore ? "Save this version again as the newest" : "Save or undo your edits first"}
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
    </section>
  );
}
