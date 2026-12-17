import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router-dom";
import { api, STATUS_LABEL, type JobListItem, type QueueItem, type Summary, type Verdict } from "../api/client";
import { usePasteAnywhere } from "../hooks/usePasteAnywhere";
import { announceChange } from "../theme/theme";
import { Home } from "./Home";
import { JobScreen } from "./job/JobScreen";
import "./Jobs.css";

/** Score tile colour follows the verdict, the same as on the Job screen. */
export const VERDICT_CLASS: Record<Verdict, string> = { Apply: "positive", "Apply with changes": "caution", Skip: "negative" };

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
 * home screen) on the right.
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
  const [summary, setSummary] = useState<Summary | null>(null);
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<Tab>(() => (localStorage.getItem(TAB_KEY) as Tab | null) ?? "todo");

  // Reload the rail. Called on start, after a paste, and whenever the open job changes.
  const refresh = useCallback(() => {
    api.listJobs().then(setJobs).catch(() => setNotice("Couldn't load your jobs. Is the backend running?"));
    api.getQueue().then(setQueue).catch(() => undefined);
    api.getSummary().then(setSummary).catch(() => undefined);
    announceChange(); // the top bar's weekly count and usage
  }, []);

  useEffect(refresh, [refresh]);

  // "/" jumps to the search box (as on GitHub and Gmail), unless you're typing somewhere.
  const searchRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement;
      if (event.key !== "/" || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      event.preventDefault();
      searchRef.current?.focus();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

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
        const { job, already_saved } = await api.createJob(text);
        refresh();
        navigate(`/jobs/${job.id}`);
        if (already_saved) {
          const when = new Date(job.created_at).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
          setNotice(`You saved this advert on ${when}. Opened it.`);
        }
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
  // Searching looks through every job, whatever the tab.
  const query = search.trim().toLowerCase();
  const shown = query
    ? jobs.filter(({ job }) => `${job.title ?? ""} ${job.company ?? ""}`.toLowerCase().includes(query))
    : jobs.filter(current.matches);

  return (
    <div className="jobs">
      <aside className="rail" aria-label="Saved jobs">
        <button className="rail-paste" onClick={() => navigate("/")}>
          + Paste a job <span className="muted">· Ctrl+V</span>
        </button>
        {notice && (
          <p className="rail-notice" role="status">
            {notice}
          </p>
        )}
        <label className="rail-search">
          <span className="visually-hidden">Search jobs</span>
          <input
            ref={searchRef}
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setSearch("")}
            placeholder="Search title or company  ( / )"
          />
        </label>
        {!query && (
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
        )}
        <ol className="rail-list">
          {shown.map((item) => (
            <li key={item.job.id}>
              <RailItem item={item} waiting={queue.find((q) => q.job_id === item.job.id)} />
            </li>
          ))}
        </ol>
        {shown.length === 0 && (
          <p className="rail-empty">
            {query ? "No job matches that search." : jobs.length === 0 ? "No jobs yet." : `Nothing in ${current.label}.`}
          </p>
        )}
      </aside>

      <section className="jobs-main">
        {jobId === null ? (
          <Home summary={summary} jobs={jobs} onSave={saveAdvert} onChanged={refresh} />
        ) : (
          <JobScreen key={jobId} jobId={jobId} queue={queue} onChanged={refresh} />
        )}
      </section>
    </div>
  );
}

/** One job in the rail: a score tile, the title, and one line about where it stands. */
function RailItem({ item, waiting }: { item: JobListItem; waiting?: QueueItem }) {
  const { job, score, verdict } = item;
  return (
    <NavLink to={`/jobs/${job.id}`} className={`rail-item${job.status === "skipped" ? " skipped" : ""}`}>
      {score !== null && verdict ? (
        <span className={`score-tile num ${VERDICT_CLASS[verdict]}`} title={`${verdict}: ${score} out of 100`}>
          {score}
        </span>
      ) : (
        <span className="score-tile empty">{waiting ? "…" : "new"}</span>
      )}
      <span className="rail-text">
        <span className="rail-title">{job.title || "Untitled job"}</span>
        <span className="rail-meta">
          {job.company || "Company not read yet"}
          <RailState item={item} waiting={waiting} />
        </span>
      </span>
    </NavLink>
  );
}

/** The one thing worth knowing about a job right now, after the company. */
function RailState({ item, waiting }: { item: JobListItem; waiting?: QueueItem }) {
  const { job, follow_up_due, closes_in_days } = item;
  if (waiting) return <> · <span className="accent-text">{waiting.status === "running" ? "analysing" : "waiting"}</span></>;
  if (follow_up_due) return <> · <span className="accent-text">follow up</span></>;
  if (job.status === "interview" || job.status === "offer")
    return <> · <span className="positive-text">{STATUS_LABEL[job.status].toLowerCase()}</span></>;
  if (job.status !== "saved") return <> · {STATUS_LABEL[job.status].toLowerCase()}</>;
  if (closes_in_days !== null && closes_in_days <= 3) {
    return closes_in_days < 0 ? <> · closed</> : (
      <> · <span className="caution-text">{closes_in_days === 0 ? "closes today" : `closes in ${closes_in_days}d`}</span></>
    );
  }
  return null;
}
