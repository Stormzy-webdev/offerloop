import { useEffect, useState } from "react";
import { api, type GapCount, type GroupStats, type Stats as StatsData } from "../api/client";
import { interviewNote, minutesAndSeconds, replyNote, type Note } from "./statsNotes";
import "./Stats.css";

const percent = (rate: number | null) => (rate === null ? "n/a" : `${Math.round(rate * 100)}%`);

/** Thresholds as shown on screen, with their plain-language meaning. */
const THRESHOLD_TEXT: [string, string][] = [
  ["silence_days", "days of silence before an application counts as no response"],
  ["min_known_outcomes", "known outcomes needed before the check says anything"],
  ["min_group_outcomes", "known outcomes a source or CV version needs before it is compared"],
  ["few_replies_below", "reply rate that counts as few replies"],
  ["mostly_share", "share of applications that counts as mostly high or low scores"],
  ["few_interviews_below", "interviews per reply that counts as few interviews"],
  ["min_interviews_for_offers", "interviews needed before no offers is worth noting"],
];

/**
 * Applications per week, reply and interview rates, and one suggestion for what to change
 * next. Everything is counted from your jobs in code. Counts sit next to every percentage,
 * and nothing is compared until there's enough data to mean something.
 */
export function Stats() {
  const [stats, setStats] = useState<StatsData | null>(null);
  const [gaps, setGaps] = useState<GapCount[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api.getStats().then(setStats).catch(() => setError("Couldn't load your stats."));
    api.getSkillGaps().then(setGaps).catch(() => undefined);
  }, []);

  if (error) return <p role="alert">{error}</p>;
  if (!stats) return <p className="muted">Loading…</p>;
  const busiest = Math.max(1, ...stats.weeks.map((week) => week.applications));

  return (
    <div className="stats-screen">
      <h1>Stats</h1>

      <section className="card advice" aria-labelledby="stuck-heading">
        <h2 id="stuck-heading">Where am I stuck?</h2>
        {stats.advice ? (
          <>
            <p className="stuck-title">{stats.advice.title}</p>
            <p>{stats.advice.detail}</p>
            <ul className="muted small">
              {stats.advice.numbers.map((line) => <li key={line}>{line}</li>)}
            </ul>
          </>
        ) : (
          <>
            <p className="stuck-title">Too early to judge</p>
            <p>
              Needs {stats.known_outcomes + stats.outcomes_needed} applications with an answer or {stats.thresholds.silence_days} days of silence.
            </p>
            <div className="progress-line">
              <span className="num">{stats.known_outcomes} of {stats.known_outcomes + stats.outcomes_needed}</span>
              <span
                className="outcome-bar"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={stats.known_outcomes + stats.outcomes_needed}
                aria-valuenow={stats.known_outcomes}
                aria-label="Known outcomes"
              >
                <span style={{ width: `${(stats.known_outcomes / (stats.known_outcomes + stats.outcomes_needed)) * 100}%` }} />
              </span>
            </div>
          </>
        )}
        <details className="thresholds">
          <summary>The numbers behind this check</summary>
          <dl>
            {THRESHOLD_TEXT.map(([key, text]) => (
              <div key={key}>
                <dt className="num">{stats.thresholds[key]}</dt>
                <dd>{text}</dd>
              </div>
            ))}
          </dl>
          <p className="muted small">Change them in config/insight.toml.</p>
        </details>
      </section>

      <dl className="stats">
        <Figure label="Applied" value={stats.applied_total} note={stats.waiting > 0 ? `${stats.waiting} still waiting` : undefined} />
        <Figure label="Replies" value={stats.replies} note={replyNote(stats)} />
        <Figure label="No response" value={stats.no_response} note={`after ${stats.thresholds.silence_days}+ days`} />
        <Figure label="Interviews" value={stats.interviews} note={interviewNote(stats)} />
        <Figure label="Offers" value={stats.offers} />
      </dl>

      <SkillGaps gaps={gaps} />

      <section className="card" aria-labelledby="time-heading">
        <h2 id="time-heading">Time from paste to sent</h2>
        {stats.median_attention_seconds === null ? (
          <p className="muted">
            Needs {stats.attention_jobs_needed} more {stats.attention_jobs_needed === 1 ? "application" : "applications"} to measure (you have{" "}
            {stats.jobs_measured}).
          </p>
        ) : (
          <p className="time-line">
            <strong className="num time-number">{minutesAndSeconds(stats.median_attention_seconds)}</strong>
            <span className="muted"> typical · {stats.under_target} of {stats.jobs_measured} under {stats.attention_target_seconds / 60} minutes</span>
          </p>
        )}
        <p className="muted small">
          Paste to Mark applied. Claude's time and breaks over {stats.thresholds["idle_gap_minutes"] ?? 10} minutes are left out.
        </p>
      </section>

      <section className="card" aria-labelledby="weeks-heading">
        <h2 id="weeks-heading">
          Applications per week <span className="muted small">· busiest week {busiest === 1 && stats.weeks.every((w) => w.applications === 0) ? 0 : busiest}</span>
        </h2>
        <ol className="weeks">
          {stats.weeks.map((week) => (
            <li key={week.week_start} title={`Week of ${week.week_start}: ${week.applications}`}>
              {week.applications > 0 && <span className="week-count num">{week.applications}</span>}
              <span className="week-bar" style={{ height: `${(week.applications / busiest) * 100}%` }} />
              <span className="week-label small muted">{new Date(week.week_start).toLocaleDateString("en-ZA", { day: "numeric", month: "short" })}</span>
            </li>
          ))}
        </ol>
      </section>

      <Groups title="By source" groups={stats.by_source} minimum={stats.thresholds.min_group_outcomes ?? 10} />
      <Groups title="By Master CV version" groups={stats.by_cv_version} minimum={stats.thresholds.min_group_outcomes ?? 10} />
    </div>
  );
}

/** What your saved adverts ask for most that your Master CV doesn't show: what to learn or build next. */
function SkillGaps({ gaps }: { gaps: GapCount[] }) {
  if (gaps.length === 0) return null;
  return (
    <section className="card">
      <h2>What to learn next</h2>
      <table className="groups">
        <thead>
          <tr>
            <th scope="col">Not shown on your Master CV</th>
            <th scope="col" className="num">Adverts</th>
            <th scope="col" className="num">Must have</th>
          </tr>
        </thead>
        <tbody>
          {gaps.map((gap) => (
            <tr key={gap.name}>
              <th scope="row">{gap.name}</th>
              <td className="num">{gap.jobs}</td>
              <td className="num">{gap.must_jobs}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Figure({ label, value, note }: { label: string; value: number; note?: string | Note }) {
  const shown = typeof note === "string" ? { text: note, muted: false } : note;
  return (
    <div className="card stat">
      <dt>{label}</dt>
      <dd className="stat-number num">{value}</dd>
      {shown && <dd className={shown.muted ? "stat-note muted" : "stat-note"}>{shown.text}</dd>}
    </div>
  );
}

function Groups({ title, groups, minimum }: { title: string; groups: GroupStats[]; minimum: number }) {
  if (groups.length === 0) return null;
  return (
    <section className="card">
      <h2>{title}</h2>
      <table className="groups">
        <thead>
          <tr><th scope="col">Group</th><th scope="col" className="num">Applied</th><th scope="col" className="num">Known</th><th scope="col" className="num">Replies</th><th scope="col" className="num">Reply rate</th></tr>
        </thead>
        <tbody>
          {groups.map((group) => (
            <tr key={group.label}>
              <th scope="row">{group.label}</th>
              <td className="num">{group.applications}</td>
              <td className="num">{group.known}</td>
              <td className="num">{group.replies}</td>
              <td className="num">
                {group.enough ? `${percent(group.reply_rate)} (${group.replies}/${group.known})` : <span className="muted">needs {minimum} known</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
