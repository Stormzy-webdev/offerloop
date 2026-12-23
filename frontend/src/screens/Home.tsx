import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type GapCount, type JobListItem, type Summary } from "../api/client";
import { MIN_ADVERT_LENGTH } from "../hooks/usePasteAnywhere";
import { followUpMessage } from "./job/followUp";
import { VERDICT_CLASS } from "./Jobs";

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

/**
 * What you see when no job is open: where the week stands, the paste box,
 * then follow-ups that are due and the best jobs still to do.
 */
export function Home({ summary, jobs, onSave, onChanged }: {
  summary: Summary | null;
  jobs: JobListItem[];
  onSave: (text: string) => Promise<void>;
  onChanged: () => void;
}) {
  const left = summary ? Math.max(summary.weekly_goal - summary.applied_this_week, 0) : null;
  const today = new Date().toLocaleDateString("en-ZA", { weekday: "long", day: "numeric", month: "long" });
  // The best-scoring jobs still to do, so the next application is one click away.
  const best = jobs
    .filter((item) => item.job.status === "saved" && item.score !== null)
    .sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
    .slice(0, 4);

  return (
    <div className="home">
      <div>
        <p className="muted home-date">{today}</p>
        <h1 className="home-title">
          {left === null ? "Your job search" : left === 0 ? "Weekly goal reached. Nice work." : `${left} ${left === 1 ? "application" : "applications"} to go this week`}
        </h1>
      </div>

      <NewJob onSave={onSave} />

      {summary && <Stats summary={summary} />}

      <div className="home-lists">
        {summary && summary.follow_ups.length > 0 && <FollowUps summary={summary} onChanged={onChanged} />}
        {best.length > 0 && (
          <section className="card" aria-labelledby="best-heading">
            <h2 id="best-heading">Best matches to do</h2>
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
          </section>
        )}
        <SkillGaps />
      </div>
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
      <h2 id="gaps-heading">Asked for, not on your CV</h2>
      <p className="muted small">Across your analysed jobs. If you do have one, answer its question on a job to add it.</p>
      <ul className="home-rows">
        {gaps.map((gap) => (
          <li key={gap.name}>
            <span className="home-row-text">
              <strong>{gap.name}</strong>
              <span className="muted small">
                {gap.jobs} {gap.jobs === 1 ? "job" : "jobs"}
                {gap.must_jobs > 0 && ` · must-have in ${gap.must_jobs}`}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** One big paste box. Ctrl+V anywhere does the same thing. */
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
      <h2 id="paste-heading">Paste a job advert</h2>
      <p className="muted">
        Copy the whole advert from LinkedIn, PNet or an email and press Ctrl+V anywhere. It's saved straight away;
        Claude only runs when you click Analyse.
      </p>
      <label className="paste-box">
        <span className="visually-hidden">Job advert text</span>
        <textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="…or paste it here" rows={4} />
      </label>
      {!tooShort && (
        <button className="primary" disabled={saving} onClick={save}>
          {saving ? "Saving…" : "Save job"}
        </button>
      )}
    </section>
  );
}

function Stats({ summary }: { summary: Summary }) {
  const share = summary.weekly_goal > 0 ? Math.min(summary.applied_this_week / summary.weekly_goal, 1) : 0;
  const replyRate = summary.applied_total > 0 ? Math.round((summary.heard_back / summary.applied_total) * 100) : null;
  return (
    <dl className="stats">
      <div className="card stat">
        <dt>This week</dt>
        <dd className="stat-number num">
          {summary.applied_this_week}
          <span className="stat-of"> / {summary.weekly_goal}</span>
        </dd>
        <dd className="stat-bar" aria-hidden="true">
          <span style={{ width: `${share * 100}%` }} className={share >= 1 ? "met" : ""} />
        </dd>
      </div>
      {summary.message_goal > 0 && (
        <div className="card stat">
          <dt>Messages this week</dt>
          <dd className="stat-number num">
            {summary.messages_this_week}
            <span className="stat-of"> / {summary.message_goal}</span>
          </dd>
          <dd className="stat-bar" aria-hidden="true">
            <span
              style={{ width: `${Math.min(summary.messages_this_week / summary.message_goal, 1) * 100}%` }}
              className={summary.messages_this_week >= summary.message_goal ? "met" : ""}
            />
          </dd>
        </div>
      )}
      <div className="card stat">
        <dt>To do</dt>
        <dd className="stat-number num">{summary.to_do}</dd>
        {summary.closing_soon > 0 && <dd className="stat-note caution-text">{summary.closing_soon} closing in the next few days</dd>}
      </div>
      <div className="card stat">
        <dt>Heard back</dt>
        <dd className="stat-number num">{summary.heard_back}</dd>
        {replyRate !== null && (
          <dd className="stat-note">
            {replyRate}% of {summary.applied_total} applications
          </dd>
        )}
      </div>
      <div className="card stat">
        <dt>Interviews</dt>
        <dd className="stat-number num">{summary.interviews}</dd>
      </div>
    </dl>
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

  return (
    <section className="card" aria-labelledby="followups-heading">
      <h2 id="followups-heading">Follow up today</h2>
      <p className="muted small">A short check-in a week after applying. Send it yourself, then tick it off.</p>
      <ul className="home-rows">
        {summary.follow_ups.map((f) => (
          <li key={f.job_id}>
            <Link to={`/jobs/${f.job_id}`} className="home-row-text">
              <strong>{f.title || "Untitled job"}</strong>
              <span className="muted small">
                {f.company || "Unknown company"}
                {f.applied_on && <> · applied {shortDate(f.applied_on)}</>}
              </span>
            </Link>
            <button
            className="quiet"
            onClick={() => void navigator.clipboard.writeText(followUpMessage({ ...f, applied_at: f.applied_on }))}
            title="Copy a short check-in message to send yourself"
          >
            Copy message
          </button>
          <button className="primary" onClick={() => void act(f.job_id, "done")}>Done</button>
            <button onClick={() => void act(f.job_id, "snooze")} title="Remind me in 3 days">In 3 days</button>
          </li>
        ))}
      </ul>
      {error && <p className="error-text" role="alert">{error}</p>}
    </section>
  );
}
