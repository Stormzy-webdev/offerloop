import { useCallback, useEffect, useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router-dom";
import { api, type JobListItem, type QueueItem, type Usage, type Verdict } from "../api/client";
import { MIN_ADVERT_LENGTH, usePasteAnywhere } from "../hooks/usePasteAnywhere";
import { JobScreen } from "./job/JobScreen";
import "./Jobs.css";

/** Score colour follows the verdict, the same as on the Job screen. */
const VERDICT_CLASS: Record<Verdict, string> = { Apply: "positive", "Apply with changes": "caution", Skip: "negative" };

/**
 * The Jobs area: a rail of saved jobs on the left, the selected job on the right.
 *
 * Ctrl+V anywhere outside a text field saves the clipboard as a new job and
 * opens it. Saving never calls Claude: the user clicks Analyse for that.
 */
export function Jobs() {
  const params = useParams();
  const jobId = params.id ? Number(params.id) : null;
  const navigate = useNavigate();

  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [notice, setNotice] = useState("");

  // Reload the rail. Called on start, after a paste, and whenever the open job changes.
  const refresh = useCallback(() => {
    api.listJobs().then(setJobs).catch(() => setNotice("Couldn't load your jobs. Is the backend running?"));
    api.getQueue().then(setQueue).catch(() => undefined);
    api.getUsage().then(setUsage).catch(() => undefined);
  }, []);

  useEffect(refresh, [refresh]);

  // While anything is waiting or running, check the queue every 2 seconds.
  useEffect(() => {
    if (queue.length === 0) return;
    const timer = window.setInterval(() => {
      api.getQueue().then((items) => {
        setQueue(items);
        if (items.length < queue.length) refresh(); // something finished
      }).catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [queue.length, refresh]);

  const saveAdvert = useCallback(
    async (text: string) => {
      setNotice("");
      try {
        const { job } = await api.createJob(text);
        refresh();
        navigate(`/jobs/${job.id}`);
      } catch (error) {
        setNotice(error instanceof Error ? error.message : "Couldn't save that advert.");
      }
    },
    [navigate, refresh],
  );

  usePasteAnywhere(saveAdvert, () =>
    setNotice("That paste was too short to be a job advert. Copy the whole advert and paste again."),
  );

  return (
    <div className="jobs">
      <aside className="rail" aria-label="Saved jobs">
        <div className="rail-head">
          <button className="primary" onClick={() => navigate("/")}>
            New job
          </button>
          <span className="rail-hint">or Ctrl+V anywhere</span>
        </div>
        {notice && (
          <p className="rail-notice" role="status">
            {notice}
          </p>
        )}
        <ol className="rail-list">
          {jobs.map(({ job, score, verdict }) => {
            const waiting = queue.find((item) => item.job_id === job.id);
            return (
              <li key={job.id}>
                <NavLink to={`/jobs/${job.id}`} className="rail-item">
                  <span className="rail-title">{job.title || "Untitled job"}</span>
                  {score !== null && verdict && (
                    <span className={`rail-score num ${VERDICT_CLASS[verdict]}`} title={`${verdict}: ${score} out of 100`}>
                      {score}
                    </span>
                  )}
                  <span className="rail-meta">
                    {job.company || "Company not read yet"}
                    {waiting && <span className="rail-badge">{waiting.status === "running" ? "Analysing" : "Waiting"}</span>}
                    {job.status === "applied" && <span className="rail-badge done">Applied</span>}
                  </span>
                </NavLink>
              </li>
            );
          })}
        </ol>
        {jobs.length === 0 && <p className="rail-empty">No jobs yet.</p>}
        {usage && (
          <p className="rail-usage" title={`Resets at midnight`}>
            Claude calls today: <span className="num">{usage.used_today}</span> of{" "}
            <span className="num">{usage.limit}</span>
          </p>
        )}
      </aside>

      <section className="jobs-main">
        {jobId === null ? (
          <NewJob onSave={saveAdvert} />
        ) : (
          <JobScreen key={jobId} jobId={jobId} queue={queue} onChanged={refresh} />
        )}
      </section>
    </div>
  );
}

/** The empty state: one big paste box. Ctrl+V anywhere does the same thing. */
function NewJob({ onSave }: { onSave: (text: string) => Promise<void> }) {
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const tooShort = text.trim().length < MIN_ADVERT_LENGTH;

  async function save() {
    setSaving(true);
    await onSave(text.trim());
    setSaving(false);
  }

  return (
    <div className="newjob">
      <h1>Paste a job advert</h1>
      <p className="muted">
        Copy the whole advert from LinkedIn, PNet or an email, then press Ctrl+V anywhere on this page.
        It's saved straight away; Claude only runs when you click Analyse.
      </p>
      <label className="newjob-box">
        <span className="visually-hidden">Job advert text</span>
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Or paste it here and click Save job"
          rows={14}
        />
      </label>
      <button className="primary" disabled={tooShort || saving} onClick={save}>
        {saving ? "Saving…" : "Save job"}
      </button>
    </div>
  );
}
