import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { DeleteJob } from "./DeleteJob";
import { AFTER_APPLYING, api, ApiError, type JobView, type QueueItem, type TailoredCV } from "../../api/client";
import { SecondOpinion } from "./SecondOpinion";
import { DEMO } from "../../api/demoMode";
import { AnalysePanel, ProgressPanel } from "./AnalysePanel";
import { GapsPanel, WritePanel } from "./GapsPanel";
import { JobTabs, useJobTab } from "./JobTabs";
import { JobHeader } from "./JobHeader";
import { History } from "./History";
import { Notes } from "./Notes";
import { PeopleCard } from "./PeopleCard";
import { PrepareCard } from "./PrepareCard";
import { ScorePanel } from "./ScorePanel";
import { SendBar } from "./SendBar";
import { TailoredPanel } from "./TailoredPanel";
import { TrackingBar } from "./TrackingBar";
import "./Job.css";

/**
 * Where this job is: Analysed → Review → Make PDF → Mark applied. A step is
 * done once its result exists; the first step not done is the current one.
 */
function Steps({ view }: { view: JobView }) {
  const left = view.tailored?.lines.filter((line) => line.state === "proposed").length ?? 0;
  const applied = AFTER_APPLYING.some((s) => s.value === view.job.status);
  // Once a job is applied for, every step is behind you, whatever was left to review.
  const steps = [
    { label: "Analysed", done: true },
    { label: left > 0 && !applied ? `Review · ${left} left` : "Reviewed", done: applied || left === 0 },
    { label: view.export || applied ? "PDF made" : "Make PDF", done: applied || view.export !== null },
    { label: applied ? "Applied" : "Mark applied", done: applied },
  ];
  const current = steps.findIndex((step) => !step.done);
  return (
    <ol className="steps" aria-label="Progress">
      {steps.map((step, index) => (
        <li key={step.label} className={step.done ? "done" : index === current ? "current" : ""} aria-current={index === current ? "step" : undefined}>
          <span className="step-mark" aria-hidden="true">{step.done ? "✓" : index + 1}</span>
          {step.label}
        </li>
      ))}
    </ol>
  );
}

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
  const [tab, setTab] = useJobTab(jobId);
  const [peopleCount, setPeopleCount] = useState(0);   // the number on the Track tab
  const navigate = useNavigate();

  // Counts loads and CV decisions, so a slow reply from before your last click never undoes it on screen.
  const latest = useRef(0);

  const load = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const loaded = await api.getJob(jobId);
      if (mine === latest.current) setView(loaded);
      setError("");
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 404 ? "not-found" : "Couldn't load this job.");
    }
  }, [jobId]);

  // After a decision on the CV: show the new CV at once, then fetch the parts worked out from it
  // (the "Before you send" checklist, what was left out, the project order).
  const showTailored = useCallback((tailored: TailoredCV) => {
    const mine = ++latest.current;
    setView((current) => current && { ...current, tailored });
    api.getJob(jobId)
      .then((loaded) => { if (mine === latest.current) setView(loaded); })
      .catch(() => undefined); // the decision itself is saved; the next load catches up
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

  // People on this job, for the badge on the Track tab. Reloaded when you come back from another tab.
  useEffect(() => {
    api.getPeople(jobId).then((data) => setPeopleCount(data.people.length)).catch(() => undefined);
  }, [jobId, tab]);

  // After a delete: back to the home screen, with the rail refreshed.
  function goHomeAfterDelete() {
    navigate("/");
    onChanged();
  }

  // The History list reloads whenever the job, its status or its PDF changes.
  const historyKey = `${view?.job.status}-${view?.export?.snapshot_id ?? 0}-${view?.analysis?.id ?? 0}-${view?.job.follow_up_on ?? ""}`;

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
      <JobHeader view={view} onEdited={async () => { await load(); onChanged(); }} onDeleted={goHomeAfterDelete} />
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
                <span className="muted">({dup.status})</span>{" "}
                {view.job.status === "saved" && view.job.id > dup.job_id && (
                  <DeleteJob jobId={view.job.id} label="Delete this copy" onDeleted={goHomeAfterDelete} />
                )}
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
            <strong>Your Master CV changed after this analysis.</strong>{" "}
            {view.cv_changes.length > 0 && <>{view.cv_changes.join(" · ")}. </>}
            {view.cv_changes_touch_cv
              ? "Some of these are facts this tailored CV uses, so it may be out of date. "
              : "None of them are used in this tailored CV, so it is still accurate. "}
            Re-analysing uses one Claude call and starts the score and lines again.
          </span>
          <button className="quiet" onClick={async () => { await api.dismissCvChange(view.job.id); await load(); }}>Not now</button>
          {!DEMO && <button onClick={async () => { await api.analyse(view.job.id); await load(); onChanged(); }}>Re-analyse</button>}
        </div>
      )}

      {active && analysis ? (
        <ProgressPanel analysis={analysis} queue={queue} onCancelled={load} />
      ) : (
        <>
          {done && view.tailored && <Steps view={view} />}
          <JobTabs
            tab={tab}
            onChange={setTab}
            counts={{ track: peopleCount + (view.job.notes.trim() ? 1 : 0) }}
          />

          {tab === "tailor" && (done && view.score ? (
            <div role="tabpanel" id="panel-tailor" aria-labelledby="tab-tailor">
              <div className="job-columns">
                <div className="job-side">
                  <ScorePanel score={view.score} requirements={view.requirements} />
                  <GapsPanel view={view} onChanged={load} />
                  {view.tailored && view.job.status === "saved" && (
                    <SecondOpinion jobId={view.job.id} tailored={view.tailored} onTailored={showTailored} />
                  )}
                </div>
                {view.tailored && (
                  <TailoredPanel
                    tailored={view.tailored}
                    ownHeadline={view.own_headline}
                    leftOut={view.left_out}
                    cvProjects={view.cv_projects}
                    onChange={showTailored}
                  />
                )}
              </div>
              {view.tailored && (
                <SendBar
                  job={view.job}
                  exported={view.export}
                  tailored={view.tailored}
                  checklist={view.checklist}
                  onTailored={showTailored}
                  onChanged={async () => { await load(); onChanged(); }}
                />
              )}
            </div>
          ) : (
            <div role="tabpanel" id="panel-tailor" aria-labelledby="tab-tailor">
              <AnalysePanel
                jobId={view.job.id}
                analysis={analysis}
                onStarted={async () => { await load(); onChanged(); }}
              />
            </div>
          ))}

          {tab === "write" && (
            <div role="tabpanel" id="panel-write" aria-labelledby="tab-write" className="job-single">
              {done && view.score ? <WritePanel view={view} /> : <p className="muted">Analyse this job first. The drafts come with the analysis.</p>}
            </div>
          )}

          {tab === "track" && (
            <div role="tabpanel" id="panel-track" aria-labelledby="tab-track" className="job-single">
              {["replied", "interview", "offer"].includes(view.job.status) && <PrepareCard view={view} />}
              <PeopleCard jobId={view.job.id} contactHint={view.job.contact_person} />
              <Notes job={view.job} onSaved={(job) => setView((current) => current && { ...current, job })} />
              <History jobId={view.job.id} refreshKey={historyKey} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
