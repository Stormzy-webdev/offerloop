import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Analysis, type JobListItem, type QueueItem } from "../../api/client";
import { DEMO, DEMO_MESSAGE } from "../../api/demoMode";

const MODEL_NAMES: Record<string, string> = { sonnet: "Sonnet", haiku: "Haiku", opus: "Opus" };

/** m:ss since an ISO time, updated every second. */
function useElapsed(since: string | null): string {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  if (!since) return "0:00";
  const seconds = Math.max(0, Math.floor((now - new Date(since).getTime()) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** Shown while the analysis waits its turn or runs. One Claude call runs at a time. */
export function ProgressPanel({ analysis, queue, onCancelled }: {
  analysis: Analysis;
  queue: QueueItem[];
  onCancelled: () => Promise<void>;
}) {
  const elapsed = useElapsed(analysis.started_at ?? analysis.queued_at);
  const [cancelling, setCancelling] = useState(false);
  const ahead = queue.findIndex((item) => item.analysis_id === analysis.id);
  const model = MODEL_NAMES[analysis.model ?? ""] ?? "Claude";

  async function cancel() {
    setCancelling(true);
    try {
      await api.cancelAnalysis(analysis.id);
    } finally {
      await onCancelled();
      setCancelling(false);
    }
  }

  return (
    <div className="progress" role="status" aria-live="polite">
      <div className="progress-bar" aria-hidden="true">
        <span />
      </div>
      {analysis.status === "running" ? (
        <p>
          <strong>Analysing with {model}</strong> <span className="num muted">{elapsed}</span>
          <br />
          <span className="muted">Usually about a minute. You can open other jobs meanwhile.</span>
        </p>
      ) : (
        <p>
          <strong>Waiting its turn</strong>
          {ahead > 0 && <span className="muted"> · {ahead} ahead in the queue</span>}
          <br />
          <span className="muted">Analyses run one at a time. This one starts when the current one finishes.</span>
        </p>
      )}
      <button onClick={cancel} disabled={cancelling}>
        {cancelling ? "Cancelling…" : "Cancel"}
      </button>
    </div>
  );
}

/**
 * Before analysing (or after a failure): the Analyse button, and the manual
 * route for when Claude Code isn't available: copy the prompt into the Claude
 * app, paste its reply back. Both routes get the same checks.
 */
export function AnalysePanel({ jobId, analysis, onStarted }: {
  jobId: number;
  analysis: Analysis | null;
  onStarted: () => Promise<void>;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [reply, setReply] = useState("");

  if (DEMO) return <DemoNoAnalysis />;

  const failed = analysis && (analysis.status === "failed" || analysis.status === "cancelled");

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
      await onStarted();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  async function copyPrompt() {
    setError("");
    try {
      const { text } = await api.getManualPrompt(jobId);
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't copy the prompt.");
    }
  }

  return (
    <div className="analyse">
      {failed && analysis.status === "failed" && (
        <div className="notice negative" role="alert">
          <strong>The last analysis didn't finish.</strong> {analysis.error_text}
        </div>
      )}
      {failed && analysis.status === "cancelled" && <p className="muted">You cancelled the last analysis.</p>}

      <div className="analyse-main">
        <button className="primary big" disabled={busy} onClick={() => run(() => api.analyse(jobId))}>
          {busy ? "Starting…" : failed ? "Analyse again" : "Analyse"}
        </button>
        <p className="muted">
          Reads the advert, scores your fit, and drafts a tailored CV from your approved facts.
          Uses one Claude call from your Pro plan.
        </p>
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}

      <details className="manual" open={manualOpen} onToggle={(event) => setManualOpen(event.currentTarget.open)}>
        <summary>No Claude Code? Use the Claude app instead</summary>
        <ol>
          <li>
            <button onClick={copyPrompt}>{copied ? "Copied" : "Copy prompt"}</button>{" "}
            <span className="muted">then paste it into a new chat at claude.ai.</span>
          </li>
          <li>
            <label>
              Paste Claude's whole reply here
              <textarea value={reply} onChange={(event) => setReply(event.target.value)} rows={6} />
            </label>
            <button disabled={!reply.trim() || busy} onClick={() => run(() => api.sendManualReply(jobId, reply))}>
              Use this reply
            </button>
          </li>
        </ol>
      </details>
    </div>
  );
}

/** The demo can't analyse: say so, and point at the jobs that already have a saved result. */
function DemoNoAnalysis() {
  const [samples, setSamples] = useState<JobListItem[]>([]);
  useEffect(() => {
    api.listJobs().then((jobs) => setSamples(jobs.filter((item) => item.score !== null).slice(0, 3))).catch(() => undefined);
  }, []);
  return (
    <div className="analyse">
      <p>{DEMO_MESSAGE}</p>
      {samples.length > 0 && (
        <>
          <p className="muted">Open a job that has one:</p>
          <ul>
            {samples.map(({ job }) => (
              <li key={job.id}>
                <Link to={`/jobs/${job.id}`}>{job.title} at {job.company}</Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
