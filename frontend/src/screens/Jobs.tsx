import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router-dom";
import { AFTER_APPLYING, api, STATUS_LABEL, type JobListItem, type QueueItem, type Summary, type Verdict } from "../api/client";
import { DEMO } from "../api/demoMode";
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
  { value: "applied", label: "Applied", matches: (i) => AFTER_APPLYING.some((s) => s.value === i.job.status) },
  { value: "all", label: "All", matches: () => true },
];
const TAB_KEY = "offerloop.rail-tab";
/** One quiet line for an empty tab, so it says what to do next. */
const EMPTY_TEXT: Record<Tab, string> = {
  todo: "Nothing waiting. Paste a job to start.",
  followup: "No follow-ups due today.",
  applied: "Nothing applied for yet.",
  all: "No jobs yet. Paste one to start.",
};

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
  const [jobsLoaded, setJobsLoaded] = useState(false); // Home waits for this, so its cards don't jump in one by one
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [railOpen, setRailOpen] = useState(false); // only matters below 900px, where the rail is a drawer
  const [tab, setTab] = useState<Tab>(() => (localStorage.getItem(TAB_KEY) as Tab | null) ?? "todo");

  // Reload the rail. Called on start, after a paste, and whenever the open job changes.
  const refresh = useCallback(() => {
    api.listJobs().then((list) => { setJobs(list); setJobsLoaded(true); }).catch(() => setNotice("Couldn't load your jobs. Is the backend running?"));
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
      <aside
        className={`rail${railOpen ? " open" : ""}`}
        aria-label="Saved jobs"
        // On a narrow window the rail is a drawer: choosing a job or the paste button closes it.
        onClick={(e) => (e.target as HTMLElement).closest("a, .rail-paste") && setRailOpen(false)}
      >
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
                  <span className="rail-tab-count num">{count}</span>
                </button>
              );
            })}
          </div>
        )}
        {!query && tab === "todo" && <ClosedAdverts jobs={jobs} onChanged={refresh} />}
        {!DEMO && !query && tab === "todo" && <AnalyseWaiting jobs={jobs} queue={queue} onQueued={refresh} />}
        <ol className="rail-list">
          {shown.map((item) => (
            <li key={item.job.id}>
              <RailItem item={item} waiting={queue.find((q) => q.job_id === item.job.id)} />
            </li>
          ))}
        </ol>
        {shown.length === 0 && (
          <p className="rail-empty">
            {query ? "No job matches that search." : EMPTY_TEXT[current.value]}
          </p>
        )}
      </aside>

      {railOpen && <div className="rail-backdrop" onClick={() => setRailOpen(false)} />}
      <section className="jobs-main">
        <button className="rail-toggle" aria-expanded={railOpen} onClick={() => setRailOpen(true)}>
          Jobs <span className="num muted">{jobs.length}</span>
        </button>
        {jobId === null ? (
          <Home summary={summary} jobs={jobs} loaded={jobsLoaded && summary !== null} onSave={saveAdvert} onChanged={refresh} />
        ) : (
          <JobScreen key={jobId} jobId={jobId} queue={queue} onChanged={refresh} />
        )}
      </section>
    </div>
  );
}

/** To-do jobs whose closing date has passed: one click moves them all to Expired (undo: Move back to To do on each). */
function ClosedAdverts({ jobs, onChanged }: { jobs: JobListItem[]; onChanged: () => void }) {
  const closed = jobs.filter((item) => item.job.status === "saved" && item.closes_in_days !== null && item.closes_in_days < 0);
  const [busy, setBusy] = useState(false);
  if (closed.length === 0) return null;

  async function markAll() {
    setBusy(true);
    for (const item of closed) await api.setStatus(item.job.id, "expired").catch(() => undefined);
    setBusy(false);
    onChanged();
  }

  return (
    <div className="analyse-waiting">
      <p className="small">
        {closed.length} {closed.length === 1 ? "advert has" : "adverts have"} closed.
      </p>
      <button disabled={busy} onClick={() => void markAll()}>Mark {closed.length === 1 ? "it" : "them"} expired</button>
    </div>
  );
}

/**
 * "Analyse n waiting jobs": for when several adverts are saved but not analysed.
 * Still a deliberate click, and it shows what it will cost (Claude calls left
 * today) before anything runs. The queue then works through them one at a time.
 */
function AnalyseWaiting({ jobs, queue, onQueued }: { jobs: JobListItem[]; queue: QueueItem[]; onQueued: () => void }) {
  const [asking, setAsking] = useState(false);
  const [left, setLeft] = useState<number | null>(null);
  const [message, setMessage] = useState("");

  const waiting = jobs.filter(
    (item) =>
      item.job.status === "saved" &&
      item.score === null &&
      (item.closes_in_days === null || item.closes_in_days >= 0) &&
      !queue.some((q) => q.job_id === item.job.id),
  );
  if (waiting.length < 2 && !message) return null;

  async function ask() {
    setMessage("");
    try {
      const usage = await api.getUsage();
      setLeft(Math.max(usage.limit - usage.used_today - queue.length, 0));
      setAsking(true);
    } catch {
      setMessage("Couldn't check your Claude usage.");
    }
  }

  async function start() {
    const batch = waiting.slice(0, left ?? 0);   // newest first, as listed; never more than today's calls left
    setAsking(false);
    for (const item of batch) {
      try {
        await api.analyse(item.job.id);
      } catch (failure) {
        setMessage(failure instanceof Error ? failure.message : "Couldn't queue a job.");
        break;
      }
    }
    onQueued();
  }

  if (asking && left !== null) {
    const count = Math.min(waiting.length, left);
    return (
      <div className="analyse-waiting" role="alertdialog" aria-label="Confirm analysing waiting jobs">
        {count === 0 ? (
          <p className="small">You've used all of today's Claude calls. Try again after the limit resets.</p>
        ) : (
          <p className="small">
            This analyses <strong>{count}</strong> {count === 1 ? "job" : "jobs"} and uses {count} of your {left} Claude calls left today.
            {waiting.length > count && ` ${waiting.length - count} more will wait.`}
          </p>
        )}
        <div className="analyse-waiting-actions">
          {count > 0 && <button className="primary" onClick={() => void start()}>Analyse {count}</button>}
          <button className="quiet" onClick={() => setAsking(false)}>Cancel</button>
        </div>
      </div>
    );
  }
  return (
    <div className="analyse-waiting">
      {waiting.length >= 2 && <button onClick={() => void ask()}>Analyse {waiting.length} waiting jobs</button>}
      {message && <p className="small error-text" role="alert">{message}</p>}
    </div>
  );
}

/** One job in the rail: a score tile, the title, and one line about where it stands. */
function RailItem({ item, waiting }: { item: JobListItem; waiting?: QueueItem }) {
  const { job, score, verdict } = item;
  const fullTitle = job.title || item.title_guess || "Untitled job";
  return (
    <NavLink to={`/jobs/${job.id}`} className={`rail-item${job.status === "skipped" || job.status === "expired" ? " skipped" : ""}`}>
      {score !== null && verdict ? (
        <span className={`score-tile num ${VERDICT_CLASS[verdict]}`} title={`${verdict}: ${score} out of 100`}>
          {score}
        </span>
      ) : (
        <span className="score-tile empty">{waiting ? "…" : "new"}</span>
      )}
      <span className="rail-text">
        <span
          className={`rail-title${!job.title && item.title_guess ? " guessed" : ""}`}
          title={!job.title && item.title_guess ? "Guessed from the pasted text. Analyse to read it properly." : fullTitle}
        >
          {fullTitle}
        </span>
        <span className="rail-meta">
          {job.company || (item.title_guess && !job.title ? "not analysed yet" : "Company not read yet")}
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
