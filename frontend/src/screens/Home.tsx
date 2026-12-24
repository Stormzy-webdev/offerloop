import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type GapCount, type JobListItem, type Summary } from "../api/client";
import { MIN_ADVERT_LENGTH } from "../hooks/usePasteAnywhere";
import { followUpMessage } from "./job/followUp";
import { VERDICT_CLASS } from "./Jobs";

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

function greeting(hour: number): string {
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

/**
 * What you see when no job is open: a greeting, the paste box, a quiet strip of
 * numbers, then follow-ups that are due and the best jobs still to do.
 */
export function Home({ summary, jobs, loaded, onSave, onChanged }: {
  summary: Summary | null;
  jobs: JobListItem[];
  loaded: boolean;   // false until the numbers and the job list are both here
  onSave: (text: string) => Promise<void>;
  onChanged: () => void;
}) {
  const now = new Date();
  const today = now.toLocaleDateString("en-ZA", { weekday: "long", day: "numeric", month: "long" });
  const goalReached = summary !== null && summary.weekly_goal > 0 && summary.applied_this_week >= summary.weekly_goal;
  // The best-scoring jobs still to do, so the next application is one click away.
  const best = jobs
    .filter((item) => item.job.status === "saved" && item.score !== null)
    .sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
    .slice(0, 4);

  // To-do jobs whose advert closes within 3 days, soonest first. Hidden when there are none.
  const closing = jobs
    .filter((item) => item.job.status === "saved" && item.closes_in_days !== null && item.closes_in_days >= 0 && item.closes_in_days <= 3)
    .sort((a, b) => (a.closes_in_days ?? 0) - (b.closes_in_days ?? 0));

  return (
    <div className="home">
      <header>
        <p className="muted home-date">{today}</p>
        <h1 className="home-title">{greeting(now.getHours())}</h1>
        {goalReached && <p className="muted home-sub">You've reached this week's goal. Nice work.</p>}
      </header>

      <NewJob onSave={onSave} />

      {/* Hold the space until everything has loaded, so nothing jumps down the page as it arrives. */}
      {!loaded && <div className="home-pending" aria-hidden="true" />}
      {loaded && summary && <Stats summary={summary} />}

      {loaded && closing.length > 0 && (
        <section className="card" aria-labelledby="closing-heading">
          <h2 id="closing-heading">Closing soon</h2>
          <ul className="home-rows">
            {closing.map(({ job, closes_in_days }) => (
              <li key={job.id}>
                <span className="home-row-text">
                  <strong className="clamp-2">{job.title || "Untitled job"}</strong>
                  <span className="muted small">{job.company || "Unknown company"}</span>
                </span>
                <span className="caution-text small keep-together">
                  {closes_in_days === 0 ? "closes today" : closes_in_days === 1 ? "closes tomorrow" : `closes in ${closes_in_days} days`}
                </span>
                <Link to={`/jobs/${job.id}`} className="home-open">Open</Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {loaded && <div className="home-lists">
        {summary && <FollowUps summary={summary} onChanged={onChanged} />}
        <section className="card" aria-labelledby="best-heading">
          <h2 id="best-heading">Best matches to do</h2>
          {best.length === 0 ? (
            <p className="muted small home-empty">Nothing scored and waiting. Paste an advert and analyse it.</p>
          ) : (
            <ul className="home-rows">
              {best.map(({ job, score, verdict }) => (
                <li key={job.id}>
                  <span className={`score-tile num ${verdict ? VERDICT_CLASS[verdict] : ""}`}>{score}</span>
                  <span className="home-row-text">
                    <strong>{job.title || "Untitled job"}</strong>
                    <span className="muted small">{job.company || "Unknown company"}</span>
                  </span>
                  <Link to={`/jobs/${job.id}`} className="home-open">Open</Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>}

      {loaded && <SkillGaps />}
    </div>
  );
}

/**
 * The skills your saved jobs ask for most that your Master CV doesn't show: what to learn,
 * or what to add to your facts if you do have it. Worked out in code from saved analyses.
 */
function SkillGaps() {
  const [gaps, setGaps] = useState<GapCount[]>([]);
  useEffect(() => {
    api.getSkillGaps().then(setGaps).catch(() => undefined);
  }, []);
  if (gaps.length === 0) return null;
  return (
    <section className="card" aria-labelledby="gaps-heading">
      <h2 id="gaps-heading" title="Across your analysed jobs. If you do have one, answer its question on a job to add it.">Asked for, not on your CV</h2>
      <ul className="gap-list">
        {gaps.map((gap) => (
          <li key={gap.name}>
            <strong>{gap.name}</strong>
            <span className="muted small">
              {gap.jobs} {gap.jobs === 1 ? "job" : "jobs"}
              {gap.must_jobs > 0 && ` · must-have in ${gap.must_jobs}`}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** A short paste box. Ctrl+V anywhere does the same thing. */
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
    <section className="paste-zone" aria-labelledby="paste-heading">
      <div className="paste-intro">
        <h2 id="paste-heading">Paste a job advert</h2>
        <p className="muted small">
          Ctrl+V anywhere. Claude only runs when you click Analyse.
        </p>
      </div>
      <label className="paste-box">
        <span className="visually-hidden">Job advert text</span>
        <textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="…or paste it here" rows={3} />
      </label>
      <button className="primary" disabled={saving || tooShort} onClick={save}>
        {saving ? "Saving…" : "Save job"}
      </button>
    </section>
  );
}

/** One quiet strip of numbers. Only the two weekly goals get a bar. */
function Stats({ summary }: { summary: Summary }) {
  return (
    <dl className="stat-strip">
      <Goal label="This week" done={summary.applied_this_week} goal={summary.weekly_goal} />
      {summary.message_goal > 0 && <Goal label="Messages" done={summary.messages_this_week} goal={summary.message_goal} />}
      <div className="stat-cell">
        <dt>To do</dt>
        <dd className="stat-number num">{summary.to_do}</dd>
        {summary.closing_soon > 0 && <dd className="stat-note caution-text">{summary.closing_soon} closing soon</dd>}
      </div>
      <div className="stat-cell">
        <dt>Heard back</dt>
        <dd className="stat-number num">{summary.heard_back}</dd>
        {summary.applied_total > 0 && <dd className="stat-note">of {summary.applied_total} applied</dd>}
      </div>
      <div className="stat-cell">
        <dt>Interviews</dt>
        <dd className="stat-number num">{summary.interviews}</dd>
      </div>
    </dl>
  );
}

function Goal({ label, done, goal }: { label: string; done: number; goal: number }) {
  const share = goal > 0 ? Math.min(done / goal, 1) : 0;
  return (
    <div className="stat-cell">
      <dt>{label}</dt>
      <dd className="stat-number num">
        {done}
        <span className="stat-of"> / {goal}</span>
      </dd>
      <dd className="stat-bar" aria-hidden="true">
        <span style={{ width: `${share * 100}%` }} className={share >= 1 ? "met" : ""} />
      </dd>
    </div>
  );
}

/** Follow-ups due today or earlier. Offerloop never sends anything: you follow up, then click Done. */
function FollowUps({ summary, onChanged }: { summary: Summary; onChanged: () => void }) {
  const [error, setError] = useState("");

  async function act(jobId: number, action: "done" | "snooze") {
    setError("");
    try {
      await api.followUp(jobId, action);
      onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Something went wrong.");
    }
  }

  async function close(jobId: number) {
    setError("");
    try {
      await api.setStatus(jobId, "no_reply");
      onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Something went wrong.");
    }
  }

  return (
    <section className="card" aria-labelledby="followups-heading">
      <h2 id="followups-heading" title="A short check-in a week after applying. Send it yourself, then tick it off.">Follow up today</h2>
      {summary.follow_ups.length === 0 && summary.silent.length === 0 ? (
        <p className="muted small home-empty">Nothing to follow up today.</p>
      ) : (
        <>
          <ul className="home-rows">
            {summary.follow_ups.map((f) => (
              <li key={f.job_id} className="follow-row">
                <Link to={`/jobs/${f.job_id}`} className="home-row-text">
                  <strong className="clamp-2">{f.title || "Untitled job"}</strong>
                  <span className="muted small">
                    {f.company || "Unknown company"}
                    {f.applied_on && <> · <span className="keep-together">applied {shortDate(f.applied_on)}</span></>}
                  </span>
                </Link>
                <span className="follow-actions">
                  <button
                    className="quiet"
                    onClick={() => void navigator.clipboard.writeText(followUpMessage({ ...f, applied_at: f.applied_on }))}
                    title="Copy a short check-in message to send yourself"
                  >
                    Copy
                  </button>
                  <button onClick={() => void act(f.job_id, "snooze")} title="Remind me in 3 days">In 3 days</button>
                  <button className="primary" onClick={() => void act(f.job_id, "done")}>Done</button>
                </span>
              </li>
            ))}
          </ul>
          {summary.silent.length > 0 && (
            <ul className="home-rows">
              {summary.silent.map((s) => (
                <li key={s.job_id} className="follow-row">
                  <Link to={`/jobs/${s.job_id}`} className="home-row-text">
                    <strong className="clamp-2">{s.title || "Untitled job"}</strong>
                    <span className="muted small">
                      {s.company || "Unknown company"} · <span className="keep-together">their window ended {shortDate(s.since)}</span>
                    </span>
                  </Link>
                  <span className="follow-actions">
                    <button onClick={() => void close(s.job_id)} title="They said no reply means no. Moves it out of Applied.">Close: no response</button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {error && <p className="error-text" role="alert">{error}</p>}
    </section>
  );
}
