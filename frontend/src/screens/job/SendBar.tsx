import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { AFTER_APPLYING, api, isBlocked, type CheckItem, type Export, type Job, type TailoredCV } from "../../api/client";
import { DEMO } from "../../api/demoMode";
import { BeforeYouSend, checklistSummary } from "./BeforeYouSend";

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

/**
 * The action bar pinned to the bottom of the Job screen: how much is left to
 * review, Accept all, Make PDF, then Preview / Mark applied once a PDF exists.
 *
 * Offerloop never sends anything. "Mark applied" keeps a copy of the PDF you
 * sent and sets a follow-up date a week later; Undo (in TrackingBar, under
 * the job title) puts everything back.
 */
export function SendBar({ job, exported, tailored, checklist, onTailored, onChanged }: {
  job: Job;
  exported: Export | null;
  tailored: TailoredCV;
  checklist: CheckItem[];
  onTailored: (cv: TailoredCV) => void;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState<"" | "pdf" | "applied" | "status" | "accept">("");
  const [error, setError] = useState("");
  const [preview, setPreview] = useState(false);
  const [listOpen, setListOpen] = useState(false);
  const [confirming, setConfirming] = useState(false); // "N things to fix. Send anyway?"
  const [acceptedAll, setAcceptedAll] = useState(false); // after "Accept all": say what it couldn't accept
  const applied = AFTER_APPLYING.some((s) => s.value === job.status);
  const skipped = job.status === "skipped" || job.status === "expired";

  const toReview = tailored.lines.filter((line) => line.state === "proposed");
  const acceptable = toReview.filter((line) => !isBlocked(line)).length;
  const blocked = toReview.length - acceptable; // counted from the CV, so the message goes once you've dealt with them

  const toFix = checklist.filter((item) => item.severity === "fix" && !item.passed).length;
  const summary = checklistSummary(checklist);

  // C opens and closes the "Before you send" list, unless you're typing in a box.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.ctrlKey || event.altKey || event.metaKey || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (event.key.toLowerCase() === "c") setListOpen((open) => !open);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  async function run(kind: typeof busy, action: () => Promise<unknown>) {
    setBusy(kind);
    setError("");
    try {
      await action();
      await onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Something went wrong.");
    } finally {
      setBusy("");
    }
  }

  async function acceptAll() {
    setBusy("accept");
    setError("");
    try {
      const result = await api.acceptAll(tailored.id);
      onTailored(result.tailored);
      setAcceptedAll(true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't accept the changes.");
    } finally {
      setBusy("");
    }
  }

  const open = !applied && !skipped;
  return (
    <div className="actionbar" role="region" aria-label="Send">
      <div className="actionbar-status">
        {exported ? (
          <>
            <a className="actionbar-file" href={api.exportUrl(exported.file)} target="_blank" rel="noreferrer">
              {exported.file}
            </a>
            <span className="muted small">
              {exported.pages} {exported.pages === 1 ? "page" : "pages"} · made {shortDate(exported.created_at)}
              {DEMO && <span title="The demo can't print: your edits aren't in this PDF."> · sample PDF</span>}
              {exported.cut.length > 0 && <> · <button className="linklike" title="See what was left out" onClick={() => setListOpen(true)}>{exported.cut.length} cut to fit</button></>}
            </span>
          </>
        ) : toReview.length > 0 ? (
          <strong className="accent-text" title="Unreviewed lines go into the PDF in your original wording.">
            {toReview.length} to review
          </strong>
        ) : (
          <strong className="positive-text">All changes reviewed</strong>
        )}
        {acceptedAll && blocked > 0 && (
          <span className="error-text small" role="alert">{blocked} blocked {blocked === 1 ? "line needs" : "lines need"} an edit or an override.</span>
        )}
        {error && <span className="error-text small" role="alert">{error}</span>}
      </div>

      <div className="actionbar-buttons">
        <button
          className={`quiet checklist-button ${summary.tone}`}
          aria-expanded={listOpen}
          onClick={() => setListOpen(!listOpen)}
          title="Before you send (C)"
        >
          <span className="hide-narrow">Before you send: </span>{summary.text}
        </button>
        {open && (
          <button className="quiet" disabled={busy !== ""} onClick={() => run("status", () => api.setStatus(job.id, "skipped"))}>
            Not applying
          </button>
        )}
        {open && acceptable > 0 && (
          <button className="outline" disabled={busy !== ""} onClick={() => void acceptAll()}>
            {busy === "accept" ? "Accepting…" : acceptable === toReview.length ? `Accept all ${acceptable}` : `Accept ${acceptable} that pass`}
          </button>
        )}
        {exported && (
          <>
            <button onClick={() => setPreview(true)}>Preview</button>
            {!DEMO && <button className="quiet" onClick={() => void api.openExportsFolder()}>Show in folder</button>}
          </>
        )}
        {open && (
          <button className={exported ? "" : "primary"} disabled={busy !== ""} onClick={() => run("pdf", () => api.makePdf(job.id))}>
            {busy === "pdf" ? "Making PDF…" : exported ? "Make again" : "Make PDF"}
          </button>
        )}
        {open && exported && !confirming && (
          <button
            className="primary"
            disabled={busy !== ""}
            onClick={() => (toFix > 0 ? setConfirming(true) : void run("applied", () => api.markApplied(job.id)))}
          >
            {busy === "applied" ? "Saving…" : "Mark applied"}
          </button>
        )}
        {open && exported && confirming && (
          <span className="confirm-send" role="alert">
            <span className="small">{toFix} {toFix === 1 ? "thing" : "things"} to fix. Send anyway?</span>
            <button className="quiet" onClick={() => { setConfirming(false); setListOpen(true); }}>Show me</button>
            <button className="primary" disabled={busy !== ""} onClick={() => { setConfirming(false); void run("applied", () => api.markApplied(job.id)); }}>
              Send anyway
            </button>
          </span>
        )}
      </div>
      {listOpen && (
        <BeforeYouSend checklist={checklist} job={job} tailored={tailored} exported={exported} onChanged={onChanged} onClose={() => setListOpen(false)} />
      )}
      {preview && exported && <PdfPreview file={exported.file} onClose={() => setPreview(false)} />}
    </div>
  );
}

/**
 * The PDF in a large overlay, shown by the browser's own PDF viewer, so you
 * can check it without leaving the job. Esc or a click outside closes it.
 */
function PdfPreview({ file, onClose }: { file: string; onClose: () => void }) {
  const [opened] = useState(() => Date.now()); // fixed per opening, so a redraw doesn't reload the PDF
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // Drawn on <body>: inside the action bar, its blur would trap this full-window overlay in the bar.
  return createPortal(
    <div className="pdf-overlay" role="dialog" aria-modal="true" aria-label={`Preview of ${file}`} onClick={onClose}>
      <div className="pdf-frame" onClick={(event) => event.stopPropagation()}>
        <div className="pdf-bar">
          <span className="small">{file}</span>
          <a href={api.exportUrl(file)} target="_blank" rel="noreferrer" className="small">Open in a tab</a>
          <button className="quiet" onClick={onClose} autoFocus>Close</button>
        </div>
        {/* The query string makes the browser load the newest PDF, not a cached one. */}
        <iframe title={file} src={`${api.exportUrl(file)}?v=${opened}#view=FitH`} />
      </div>
    </div>,
    document.body,
  );
}
