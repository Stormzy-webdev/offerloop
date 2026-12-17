import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type Summary } from "../api/client";
import { MIN_ADVERT_LENGTH } from "../hooks/usePasteAnywhere";
import { WeekProgress } from "./Jobs";

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

/**
 * What you see when no job is open: the paste box first (the main job of the
 * app), then this week's progress and any follow-ups that are due.
 */
export function Home({ summary, onSave, onChanged }: {
  summary: Summary | null;
  onSave: (text: string) => Promise<void>;
  onChanged: () => void;
}) {
  return (
    <div className="home">
      <NewJob onSave={onSave} />
      {summary && summary.follow_ups.length > 0 && <FollowUps summary={summary} onChanged={onChanged} />}
      {summary && <Overview summary={summary} />}
    </div>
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
    <section className="newjob">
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
          rows={8}
        />
      </label>
      <button className="primary" disabled={tooShort || saving} onClick={save}>
        {saving ? "Saving…" : "Save job"}
      </button>
    </section>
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
    <section className="home-card" aria-labelledby="followups-heading">
      <h2 id="followups-heading">
        Follow up <span className="home-count num">{summary.follow_ups.length}</span>
      </h2>
      <p className="muted small">A short, polite check-in a week after applying. Send it yourself, then click Done.</p>
      <ul className="followups">
        {summary.follow_ups.map((f) => (
          <li key={f.job_id}>
            <Link to={`/jobs/${f.job_id}`} className="followup-job">
              <strong>{f.title || "Untitled job"}</strong>
              <span className="muted">
                {f.company || "Unknown company"}
                {f.applied_on && <> · applied {shortDate(f.applied_on)}</>}
              </span>
            </Link>
            <span className="followup-actions">
              <button onClick={() => void act(f.job_id, "done")}>Done</button>
              <button className="quiet" onClick={() => void act(f.job_id, "snooze")} title="Remind me in 3 days">
                Later
              </button>
            </span>
          </li>
        ))}
      </ul>
      {error && <p className="error-text" role="alert">{error}</p>}
    </section>
  );
}

/** The numbers that tell you how the search is going. */
function Overview({ summary }: { summary: Summary }) {
  const replyRate = summary.applied_total > 0 ? Math.round((summary.heard_back / summary.applied_total) * 100) : null;
  return (
    <section className="home-card" aria-labelledby="overview-heading">
      <h2 id="overview-heading">Your search</h2>
      <WeekProgress done={summary.applied_this_week} goal={summary.weekly_goal} />
      <dl className="stats">
        <div>
          <dt>To do</dt>
          <dd className="num">{summary.to_do}</dd>
          {summary.closing_soon > 0 && <dd className="stats-note caution">{summary.closing_soon} closing soon</dd>}
        </div>
        <div>
          <dt>Applied</dt>
          <dd className="num">{summary.applied_total}</dd>
        </div>
        <div>
          <dt>Heard back</dt>
          <dd className="num">{summary.heard_back}</dd>
          {replyRate !== null && <dd className="stats-note">{replyRate}% of applications</dd>}
        </div>
        <div>
          <dt>Interviews</dt>
          <dd className="num">{summary.interviews}</dd>
        </div>
      </dl>
    </section>
  );
}
