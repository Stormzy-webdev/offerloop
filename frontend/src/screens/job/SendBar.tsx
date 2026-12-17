import { useEffect, useState } from "react";
import { AFTER_APPLYING, api, isBlocked, type Export, type Job, type TailoredCV } from "../../api/client";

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
export function SendBar({ job, exported, tailored, onTailored, onChanged }: {
  job: Job;
  exported: Export | null;
  tailored: TailoredCV;
  onTailored: (cv: TailoredCV) => void;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState<"" | "pdf" | "applied" | "status" | "accept">("");
  const [error, setError] = useState("");
  const [preview, setPreview] = useState(false);
  const applied = AFTER_APPLYING.some((s) => s.value === job.status);
  const skipped = job.status === "skipped" || job.status === "expired";

  const toReview = tailored.lines.filter((line) => line.state === "proposed");
  const blocked = tailored.lines.filter(isBlocked).length;
  const acceptable = toReview.filter((line) => !isBlocked(line)).length;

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
      if (result.left_blocked > 0) {
        setError(`${result.left_blocked} blocked ${result.left_blocked === 1 ? "line needs" : "lines need"} an edit or an override.`);
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't accept the changes.");
    } finally {
      setBusy("");
    }
  }

  const open = !applied && !skipped;
  // A second page that's mostly empty looks unfinished: offer to squeeze it onto one (cuts the least relevant bullets).
  const halfEmpty = open && exported !== null && exported.pages === 2 && exported.last_page_fill < 0.5;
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
              {exported.cut.length > 0 && <> · <span title={exported.cut.join("\n")}>{exported.cut.length} cut to fit</span></>}
              {!exported.readability.ok && <> · <span className="caution-text" title={exported.readability.problems.join("\n")}>check before sending</span></>}
            </span>
            {halfEmpty && (
              <span className="small">
                <span className="caution-text">Page 2 is {Math.round(exported.last_page_fill * 100)}% full.</span>{" "}
                <button className="quiet" disabled={busy !== ""} onClick={() => run("pdf", () => api.makePdf(job.id, 1))}>
                  Fit to one page
                </button>
              </span>
            )}
          </>
        ) : toReview.length > 0 ? (
          <>
            <strong className="accent-text">{toReview.length} {toReview.length === 1 ? "change" : "changes"} to review</strong>
            <span className="muted small">Unreviewed lines go into the PDF in your original wording.</span>
          </>
        ) : (
          <strong className="positive-text">All changes reviewed</strong>
        )}
        {blocked > 0 && !exported && <span className="negative-text small">{blocked} blocked</span>}
        {error && <span className="error-text small" role="alert">{error}</span>}
      </div>

      <div className="actionbar-buttons">
        {open && (
          <button className="quiet" disabled={busy !== ""} onClick={() => run("status", () => api.setStatus(job.id, "skipped"))}>
            Not applying
          </button>
        )}
        {open && acceptable > 0 && (
          <button className="outline" disabled={busy !== ""} onClick={() => void acceptAll()}>
            {busy === "accept" ? "Accepting…" : `Accept all ${acceptable}`}
          </button>
        )}
        {exported && (
          <>
            <button onClick={() => setPreview(true)}>Preview</button>
            <button className="quiet" onClick={() => void api.openExportsFolder()}>Show in folder</button>
          </>
        )}
        {open && (
          <button className={exported ? "" : "primary"} disabled={busy !== ""} onClick={() => run("pdf", () => api.makePdf(job.id))}>
            {busy === "pdf" ? "Making PDF…" : exported ? "Make again" : "Make PDF"}
          </button>
        )}
        {open && exported && (
          <button className="primary" disabled={busy !== ""} onClick={() => run("applied", () => api.markApplied(job.id))}>
            {busy === "applied" ? "Saving…" : "Mark applied"}
          </button>
        )}
      </div>
      {preview && exported && <PdfPreview file={exported.file} onClose={() => setPreview(false)} />}
    </div>
  );
}

/**
 * The PDF in a large overlay, shown by the browser's own PDF viewer, so you
 * can check it without leaving the job. Esc or a click outside closes it.
 */
function PdfPreview({ file, onClose }: { file: string; onClose: () => void }) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="pdf-overlay" role="dialog" aria-modal="true" aria-label={`Preview of ${file}`} onClick={onClose}>
      <div className="pdf-frame" onClick={(event) => event.stopPropagation()}>
        <div className="pdf-bar">
          <span className="small">{file}</span>
          <a href={api.exportUrl(file)} target="_blank" rel="noreferrer" className="small">Open in a tab</a>
          <button className="quiet" onClick={onClose} autoFocus>Close</button>
        </div>
        {/* A changing query string makes the browser load the newest PDF, not a cached one. */}
        <iframe title={file} src={`${api.exportUrl(file)}?v=${Date.now()}#view=FitH`} />
      </div>
    </div>
  );
}
