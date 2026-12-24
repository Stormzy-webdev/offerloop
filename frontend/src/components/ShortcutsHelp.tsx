import { useEffect, useRef } from "react";

const SHORTCUTS: { keys: string[]; what: string }[] = [
  { keys: ["Ctrl", "V"], what: "Paste a job advert, from any screen" },
  { keys: ["/"], what: "Search your jobs" },
  { keys: ["J"], what: "Next change to review" },
  { keys: ["K"], what: "Previous change to review" },
  { keys: ["A"], what: "Accept the highlighted change" },
  { keys: ["O"], what: "Keep the original wording instead" },
  { keys: ["C"], what: "Open or close \"Before you send\" on a job" },
  { keys: ["1", "2", "3"], what: "Job tabs: Tailor, Write, Track" },
  { keys: ["Esc"], what: "Close a panel, or clear the search" },
  { keys: ["?"], what: "Show this list" },
];

/** Every keyboard shortcut in one place. Opens with "?" and closes with Esc or a click outside. */
export function ShortcutsHelp({ onClose }: { onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => (event.key === "Escape" || event.key === "?") && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="drawer-backdrop shortcuts-backdrop" onClick={onClose}>
      <div className="shortcuts" role="dialog" aria-modal="true" aria-label="Keyboard shortcuts" onClick={(event) => event.stopPropagation()}>
        <header className="drawer-head">
          <h2>Keyboard shortcuts</h2>
          <button className="quiet" ref={closeRef} onClick={onClose}>Close</button>
        </header>
        <dl>
          {SHORTCUTS.map(({ keys, what }) => (
            <div key={what}>
              <dt>{keys.map((key) => <kbd key={key}>{key}</kbd>)}</dt>
              <dd>{what}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}
