import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, type JobView, type QueueItem } from "../../api/client";
import { AnalysePanel, ProgressPanel } from "./AnalysePanel";
import { GapsPanel } from "./GapsPanel";
import { JobHeader } from "./JobHeader";
import { ScorePanel } from "./ScorePanel";
import { SendBar } from "./SendBar";
import { TailoredPanel } from "./TailoredPanel";
import { TrackingBar } from "./TrackingBar";
import "./Job.css";

interface Props {
  jobId: number;
  queue: QueueItem[];
  /** Tell the Jobs rail something changed (title read, analysis finished, ...). */
  onChanged: () => void;
}

/**
 * One job on one screen: what it is, how well you fit, what's missing,
 * and the tailored CV to review. Everything comes from one request
 * (GET /api/jobs/{id}), which the backend assembles in jobview.py.
 */
export function JobScreen({ jobId, queue, onChanged }: Props) {
  const [view, setView] = useState<JobView | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setView(await api.getJob(jobId));
      setError("");
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 404 ? "not-found" : "Couldn't load this job.");
    }
  }, [jobId]);

  useEffect(() => {
    void load();
  }, [load]);

  // While the analysis waits or runs, reload every 2 seconds. When it ends,
  // refresh the rail too (the title and company are read from the advert).
  const status = view?.analysis?.status;
  const active = status === "queued" || status === "running";
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => void load(), 2000);
    return () => {
      window.clearInterval(timer);
      onChanged();
    };
  }, [active, load, onChanged]);

  if (error === "not-found") {
    return (
      <div className="job-empty">
        <h1>Job not found</h1>
        <p className="muted">
          It may have been removed. <Link to="/">Paste a new job</Link>.
        </p>
      </div>
    );
  }
  if (error) return <p className="job-error" role="alert">{error}</p>;
  if (!view) return <p className="muted job-loading">Loading…</p>;

  const analysis = view.analysis;
  const done = analysis?.status === "done" && view.score !== null;

  return (
    <div className="job">
      <JobHeader view={view} onEdited={async () => { await load(); onChanged(); }} />
      <TrackingBar job={view.job} onChanged={async () => { await load(); onChanged(); }} />

      {view.duplicates.length > 0 && (
        <div className="notice caution" role="status">
          <strong>You may have saved this job already.</strong>
          <ul>
            {view.duplicates.map((dup) => (
              <li key={dup.job_id}>
                {dup.reason}:{" "}
                <Link to={`/jobs/${dup.job_id}`}>
                  {dup.title || "Untitled job"}
                  {dup.company ? ` at ${dup.company}` : ""}
                </Link>{" "}
                <span className="muted">({dup.status})</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {view.injection_flags.length > 0 && (
        <div className="notice caution" role="status">
          <strong>This advert contains text written for an AI. It was treated as advert text and ignored.</strong>
          <ul>
            {view.injection_flags.map((flag, index) => (
              <li key={index}>
                <q>{flag.quote}</q> <span className="muted">{flag.reason}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {done && view.cv_changed && view.job.status === "saved" && (
        <div className="notice cv-changed" role="status">
          <span>
            <strong>Your Master CV changed after this analysis.</strong> Re-analyse to use your new facts. The score
            and tailored lines start again; it uses one Claude call.
          </span>
          <button onClick={async () => { await api.analyse(view.job.id); await load(); onChanged(); }}>Re-analyse</button>
        </div>
      )}

      {active && analysis ? (
        <ProgressPanel analysis={analysis} queue={queue} onCancelled={load} />
      ) : done && view.score ? (
        <div className="job-columns">
          <ScorePanel score={view.score} requirements={view.requirements} />
          <GapsPanel view={view} onChanged={load} />
          {view.tailored && (
            <TailoredPanel
              tailored={view.tailored}
              ownHeadline={view.own_headline}
              onChange={(tailored) => setView({ ...view, tailored })}
              sendBar={(toReview) => (
                <SendBar
                  job={view.job}
                  exported={view.export}
                  toReview={toReview}
                  onChanged={async () => { await load(); onChanged(); }}
                />
              )}
            />
          )}
        </div>
      ) : (
        <AnalysePanel
          jobId={view.job.id}
          analysis={analysis}
          onStarted={async () => { await load(); onChanged(); }}
        />
      )}
    </div>
  );
}
