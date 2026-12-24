import { useEffect } from "react";
import { api, type CheckItem, type Export, type Job, type TailoredCV } from "../../api/client";

const SEVERITY_NAMES: Record<CheckItem["severity"], string> = {
  fix: "Fix",
  check: "Check",
  tip: "Tip",
};

const SEVERITY_HELP: Record<CheckItem["severity"], string> = {
  fix: "Breaks one of your CV rules",
  check: "The fact check or the PDF needs a look",
  tip: "Advice only",
};

const FIX_LABELS: Record<string, string> = {
  accept_all: "Accept all",
  accept_headline: "Accept headline",
  add_back: "Add back",
  add_source: "Add as source",
  open_line: "Show line",
  edit_headline: "Edit headline",
  fit_one_page: "Fit to one page",
};

/** The text on the button in the action bar: what is left to do, in the order that matters. */
export function checklistSummary(checklist: CheckItem[]): { text: string; tone: "fix" | "check" | "tip" | "clear" } {
  const open = (severity: CheckItem["severity"]) => checklist.filter((item) => item.severity === severity && !item.passed).length;
  if (open("fix") > 0) return { text: `${open("fix")} to fix`, tone: "fix" };
  if (open("check") > 0) return { text: `${open("check")} to check`, tone: "check" };
  if (open("tip") > 0) return { text: `${open("tip")} ${open("tip") === 1 ? "tip" : "tips"}`, tone: "tip" };
  return { text: "All clear", tone: "clear" };
}

/** Scroll to a part of the CV page and flash it, so you can see which line the item means. */
function showOnPage(elementId: string) {
  const element = document.getElementById(elementId);
  if (!element) return;
  element.scrollIntoView({ block: "center", behavior: "smooth" });
  element.classList.add("pointed-at");
  window.setTimeout(() => element.classList.remove("pointed-at"), 1800);
}

/**
 * "Before you send": every check on the CV in one panel, grouped Fix / Check / Tip, passed ones folded
 * away. Each failing item has a button that does the fix (or shows you the line). Nothing here blocks
 * Make PDF or Mark applied; it only tells you what is left.
 */
export function BeforeYouSend({ checklist, job, tailored, exported, onChanged, onClose }: {
  checklist: CheckItem[];
  job: Job;
  tailored: TailoredCV;
  exported: Export | null;
  onChanged: () => Promise<void>;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function applyFix(item: CheckItem) {
    if (!item.fix) return;
    const [kind, first, second] = item.fix.split(":");
    if (kind === "open_line") {
      onClose();
      showOnPage(`line-${first}`);
      return;
    }
    if (kind === "edit_headline") {
      onClose();
      showOnPage("cv-headline");
      return;
    }
    if (kind === "accept_all") await api.acceptAll(tailored.id);
    else if (kind === "accept_headline") await api.headlineAction(tailored.id, "accept");
    else if (kind === "add_back" && first) await api.addLine(tailored.id, first);
    else if (kind === "add_source" && first && second) await api.lineAction(tailored.id, first, "add_source", second);
    else if (kind === "fit_one_page") await api.makePdf(job.id, 1);
    await onChanged();
  }

  // Bullets the last PDF left out to fit two pages. "Keep this" pins one and makes the PDF again.
  const cuts = (exported?.cut ?? []).map((text, index) => ({ text, lineId: exported?.cut_line_ids?.[index] ?? null }));
  async function keep(lineId: string) {
    await api.lineAction(tailored.id, lineId, "pin");
    await api.makePdf(job.id);
    await onChanged();
  }

  const passed = checklist.filter((item) => item.passed);
  return (
    <section className="checklist" role="dialog" aria-label="Before you send">
      <header className="checklist-head">
        <h3>Before you send</h3>
        <span className="muted small">What the PDF would print if you made it now</span>
        <button className="quiet" onClick={onClose}>Close</button>
      </header>
      {(["fix", "check", "tip"] as const).map((severity) => {
        const open = checklist.filter((item) => item.severity === severity && !item.passed);
        if (open.length === 0) return null;
        return (
          <div key={severity} className="checklist-group">
            <h4 className={`checklist-severity ${severity}`}>
              {SEVERITY_NAMES[severity]} <span className="muted small">{SEVERITY_HELP[severity]}</span>
            </h4>
            <ul>
              {open.map((item) => (
                <li key={item.id} className={`checklist-item ${severity}`}>
                  <div>
                    <strong>{item.title}</strong>
                    <p className="muted small">{item.detail}</p>
                  </div>
                  {item.fix && (
                    <button onClick={() => void applyFix(item)}>{FIX_LABELS[item.fix.split(":")[0] ?? ""] ?? "Fix"}</button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      {checklist.every((item) => item.passed) && <p className="positive-text">Everything checks out.</p>}
      {cuts.length > 0 && (
        <div className="checklist-group">
          <h4 className="checklist-severity tip">
            Cut to fit two pages <span className="muted small">Bullets that share nothing with the advert go first</span>
          </h4>
          <ul className="cut-list">
            {cuts.map((cut) => (
              <li key={cut.text} className="checklist-item tip">
                <span className="small">{cut.text}</span>
                {cut.lineId && <button onClick={() => void keep(cut.lineId!)}>Keep this</button>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {passed.length > 0 && (
        <details className="checklist-passed">
          <summary>{passed.length} passed</summary>
          <ul>
            {passed.map((item) => <li key={item.id}><span className="positive-text" aria-hidden="true">✓</span> {item.title}</li>)}
          </ul>
        </details>
      )}
    </section>
  );
}
