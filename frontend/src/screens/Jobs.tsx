import { useCallback, useEffect, useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router-dom";
import { api, STATUS_LABEL, type JobListItem, type QueueItem, type Summary, type Usage, type Verdict } from "../api/client";
import { usePasteAnywhere } from "../hooks/usePasteAnywhere";
import { Home } from "./Home";
import { JobScreen } from "./job/JobScreen";
import "./Jobs.css";

/** Score colour follows the verdict, the same as on the Job screen. */
const VERDICT_CLASS: Record<Verdict, string> = { Apply: "positive", "Apply with changes": "caution", Skip: "negative" };

/** The rail's tabs. "To do" is the default: jobs still to decide on or apply for. */
type Tab = "todo" | "followup" | "applied" | "all";
const TABS: { value: Tab; label: string; matches: (item: JobListItem) => boolean }[] = [
  { value: "todo", label: "To do", matches: (i) => i.job.status === "saved" },
  { value: "followup", label: "Follow up", matches: (i) => i.follow_up_due },
  { value: "applied", label: "Applied", matches: (i) => !["saved", "skipped"].includes(i.job.status) },
  { value: "all", label: "All", matches: () => true },
];
const TAB_KEY = "offerloop.rail-tab";

/**
 * The Jobs area: a rail of saved jobs on the left, the selected job (or the
 * home summary) on the right.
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
  const [summary, setSummary] = useState<Summary | null>(null);
  const [notice, setNotice] = useState("");
  const [tab, setTab] = useState<Tab>(() => (localStorage.getItem(TAB_KEY) as Tab | null) ?? "todo");

  // Reload the rail. Called on start, after a paste, and whenever the open job changes.
  const refresh = useCallback(() => {
    api.listJobs().then(setJobs).catch(() => setNotice("Couldn't load your jobs. Is the backend running?"));
    api.getQueue().then(setQueue).catch(() => undefined);
    api.getUsage().then(setUsage).catch(() => undefined);
    api.getSummary().then(setSummary).catch(() => undefined);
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

  function chooseTab(value: Tab) {
    setTab(value);
    localStorage.setItem(TAB_KEY, value);
  }

  // An unknown saved tab (from an older version) falls back to "All".
  const current = TABS.find((t) => t.value === tab) ?? TABS[TABS.length - 1]!;
  const shown = jobs.filter(current.matches);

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
        <div className="rail-tabs" role="tablist" aria-label="Show jobs">
          {TABS.map((t) => {
            const count = jobs.filter(t.matches).length;
            return (
              <button
                key={t.value}
                role="tab"
                aria-selected={t.value === tab}
                className={`rail-tab${t.value === tab ? " active" : ""}${t.value === "followup" && count > 0 ? " alert" : ""}`}
                onClick={() => chooseTab(t.value)}
              >
                {t.label}
                {t.value !== "all" && count > 0 && <span className="rail-tab-count num">{count}</span>}
              </button>
            );
          })}
        </div>
        <ol className="rail-list">
          {shown.map((item) => {
            const { job, score, verdict } = item;
            const waiting = queue.find((q) => q.job_id === job.id);
            return (
              <li key={job.id}>
                <NavLink to={`/jobs/${job.id}`} className={`rail-item${job.status === "skipped" ? " skipped" : ""}`}>
                  <span className="rail-title">{job.title || "Untitled job"}</span>
                  {score !== null && verdict && (
                    <span className={`rail-score num ${VERDICT_CLASS[verdict]}`} title={`${verdict}: ${score} out of 100`}>
                      {score}
                    </span>
                  )}
                  <span className="rail-meta">
                    <span className="rail-company">{job.company || "Company not read yet"}</span>
                    {waiting && <span className="rail-badge">{waiting.status === "running" ? "Analysing" : "Waiting"}</span>}
                    <RailTags item={item} />
                  </span>
                </NavLink>
              </li>
            );
          })}
        </ol>
        {shown.length === 0 && (
          <p className="rail-empty">{jobs.length === 0 ? "No jobs yet." : `Nothing in ${current.label}.`}</p>
        )}
        <div className="rail-foot">
          {summary && <WeekProgress done={summary.applied_this_week} goal={summary.weekly_goal} />}
          {usage && (
            <p className="rail-usage" title="Resets at midnight">
              Claude calls today: <span className="num">{usage.used_today}</span> of <span className="num">{usage.limit}</span>
            </p>
          )}
        </div>
      </aside>

      <section className="jobs-main">
        {jobId === null ? (
          <Home summary={summary} onSave={saveAdvert} onChanged={refresh} />
        ) : (
          <JobScreen key={jobId} jobId={jobId} queue={queue} onChanged={refresh} />
        )}
      </section>
    </div>
  );
}

/** Small tags after the company: status, follow-up due, closing soon. */
function RailTags({ item }: { item: JobListItem }) {
  const { job, follow_up_due, closes_in_days } = item;
  const tags: { text: string; tone: string }[] = [];
  if (follow_up_due) tags.push({ text: "Follow up", tone: "accent" });
  else if (job.status === "interview" || job.status === "offer") tags.push({ text: STATUS_LABEL[job.status], tone: "positive" });
  else if (job.status !== "saved") tags.push({ text: STATUS_LABEL[job.status], tone: job.status === "applied" || job.status === "replied" ? "done" : "" });
  if (closes_in_days !== null && closes_in_days <= 3) {
    tags.push(
      closes_in_days < 0
        ? { text: "Closed", tone: "" }
        : { text: closes_in_days === 0 ? "Closes today" : `Closes in ${closes_in_days}d`, tone: "caution" },
    );
  }
  return (
    <>
      {tags.map((tag) => (
        <span key={tag.text} className={`rail-badge ${tag.tone}`}>
          {tag.text}
        </span>
      ))}
    </>
  );
}

/** "This week 3 of 8" with a thin bar. The goal is set in Settings. */
export function WeekProgress({ done, goal }: { done: number; goal: number }) {
  if (goal === 0) return null;
  const share = Math.min(done / goal, 1);
  return (
    <div className="week" title="Applications marked applied since Monday">
      <span>
        This week <span className="num">{done}</span> of <span className="num">{goal}</span> applications
      </span>
      <span className="week-bar" aria-hidden="true">
        <span style={{ width: `${share * 100}%` }} className={done >= goal ? "met" : ""} />
      </span>
    </div>
  );
}
