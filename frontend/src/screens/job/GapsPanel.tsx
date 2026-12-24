import { useState } from "react";
import { announceChange } from "../../theme/theme";
import { api, type JobView, type Outreach, type Polished, type Question, type Requirement } from "../../api/client";

const CATEGORY_TEXT: Record<Requirement["category"], string> = {
  must: "Must have",
  experience: "Experience",
  location_eligibility: "Location",
  nice: "Nice to have",
  duty: "Duty",
};

/**
 * What's missing, split the way it matters:
 * - "Your CV hides it": your facts show it, the usual wording doesn't. Fixable now.
 * - "Real gaps": nothing in your facts. Only you can say if that's true.
 * Then questions about things you may have but never wrote down, and the
 * two projects to talk about in an interview.
 */
export function GapsPanel({ view, onChanged }: { view: JobView; onChanged: () => Promise<void> }) {
  const hidden = view.requirements.filter((req) => req.gap_type === "cv_hides_it");
  // Must-haves first: those are the gaps that cost points.
  // Then partial matches that come with an honest answer: worth a line in the cover note too.
  const weight = (req: Requirement) => (req.category === "nice" ? 2 : req.category === "duty" ? 1 : 0);
  const gaps = view.requirements
    .filter((req) => req.gap_type === "real_gap" || (req.status === "partial" && req.gap_type !== "cv_hides_it" && req.honest_answer))
    .sort((a, b) => Number(a.gap_type !== "real_gap") - Number(b.gap_type !== "real_gap") || weight(a) - weight(b));
  const dealbreakers = view.requirements.filter((req) => req.dealbreaker);

  return (
    <section className="panel gaps" aria-labelledby="gaps-title">
      <h2 id="gaps-title">What's missing</h2>

      {dealbreakers.length > 0 && (
        <div className="notice negative">
          <strong>Dealbreaker</strong>
          <ul>
            {dealbreakers.map((req) => (
              <li key={req.id}>
                {req.text} <span className="muted">{req.evidence_note}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <h3>
        Your CV hides it <span className="count num">{hidden.length}</span>
      </h3>
      {hidden.length === 0 ? (
        <p className="muted">None.</p>
      ) : (
        <ul className="gap-list">
          {hidden.map((req) => (
            <li key={req.id}>
              <span className="gap-text">{req.text}</span>
              {req.suggested_fix && <span className="gap-fix">{req.suggested_fix}</span>}
            </li>
          ))}
        </ul>
      )}

      <h3>
        Real gaps <span className="count num">{gaps.length}</span>
      </h3>
      {gaps.length === 0 ? (
        <p className="muted">None.</p>
      ) : (
        <ul className="gap-list compact">
          {gaps.map((req) => (
            <li key={req.id} title={req.evidence_note || undefined}>
              <span className="gap-text">{req.text}</span>
              <span className={`gap-kind ${req.category === "nice" || req.category === "duty" ? "" : "must"}`}>
                {req.gap_type === "real_gap" ? CATEGORY_TEXT[req.category] : "Partly"}
              </span>
              {req.honest_answer && (
                <details className="gap-answer">
                  <summary className="gap-answer-label">Say honestly</summary>
                  {req.honest_answer}
                </details>
              )}
            </li>
          ))}
        </ul>
      )}

      {view.questions.length > 0 && (
        <>
          <h3 title="A yes adds it to your Master CV as a new fact, used from the next analysis.">Do you have these?</h3>
          <ul className="questions">
            {view.questions.map((question) => (
              <QuestionItem key={question.id} question={question} onAnswered={onChanged} />
            ))}
          </ul>
        </>
      )}

    </section>
  );
}

/**
 * The Write tab: what to say. The two projects to talk about (with a 30-second pitch each), the message
 * to the recruiter, and the cover note. All of it was drafted in the same Claude call as the analysis.
 */
export function WritePanel({ view }: { view: JobView }) {
  return (
    <section className="panel write" aria-labelledby="write-title">
      <h2 id="write-title" className="visually-hidden">Write</h2>
      {view.best_projects.length > 0 && (
        <>
          <h3>Projects to talk about</h3>
          {view.best_projects.map((project) => (
            <details key={project.fact_id} className="project">
              <summary title={project.why}>
                <span className="project-name">{project.name}</span>
              </summary>
              <p className="pitch">{project.pitch}</p>
              {!project.check.ok && (
                <p className="error-text">Check this pitch. {project.check.problems.join(" ")}</p>
              )}
              {project.no_link ? (
                <p className="muted small">No public link for this project in your facts.</p>
              ) : (
                <a href={project.link} target="_blank" rel="noreferrer">
                  {project.link}
                </a>
              )}
            </details>
          ))}
        </>
      )}

      {view.outreach && <RecruiterNote outreach={view.outreach} jobId={view.job.id} />}
      {view.cover_note && <CoverNote note={view.cover_note} />}
      {view.best_projects.length === 0 && !view.outreach && !view.cover_note && (
        <p className="muted">Nothing drafted for this job.</p>
      )}
    </section>
  );
}

/**
 * A short message to the recruiter, ready to copy. Offerloop never sends it and
 * never looks anyone up: the LinkedIn search is a phrase for you to type.
 */
function RecruiterNote({ outreach, jobId }: { outreach: Outreach; jobId: number }) {
  const [copied, setCopied] = useState(false);
  const [logged, setLogged] = useState(false);

  // You sent it yourself: log it so it counts toward this week's message goal (undo it in the People card).
  async function markSent() {
    await api.logMessage(jobId, null);
    announceChange();
    setLogged(true);
  }

  async function copy() {
    await navigator.clipboard.writeText(outreach.note);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  }

  return (
    <details className="draft" open>
      <summary>
        <h3>Message to the recruiter</h3>
        {!outreach.check.ok && <span className="draft-warn">check wording</span>}
      </summary>
      <p className="muted small">
        To: {outreach.contact_type}
        {outreach.linkedin_search && <> · search LinkedIn for “{outreach.linkedin_search}”</>}
      </p>
      <blockquote className="note-draft">{outreach.note}</blockquote>
      {!outreach.check.ok && (
        <div className="notice caution">
          <strong>Check before sending:</strong>
          <ul>
            {outreach.check.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="people-actions">
        <button onClick={() => void copy()}>{copied ? "Copied" : "Copy message"}</button>
        <button className="quiet" disabled={logged} onClick={() => void markSent()}>{logged ? "Logged" : "Message sent"}</button>
      </div>
    </details>
  );
}

/**
 * A short cover note for the application, written from your facts. It names the one
 * gap honestly, so the fact check may flag that tool: read the warning, it's expected.
 */
function CoverNote({ note }: { note: Outreach }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(note.note);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  }

  return (
    <details className="draft" open>
      <summary>
        <h3>Cover note</h3>
        {!note.check.ok && <span className="draft-warn">check wording</span>}
      </summary>
      <blockquote className="note-draft">{note.note}</blockquote>
      {!note.check.ok && (
        <div className="notice caution">
          <strong>Check before sending:</strong>
          <ul>
            {note.check.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      <button onClick={() => void copy()} title="A tool named here as something you haven't used yet is fine. Anything else should come out.">
        {copied ? "Copied" : "Copy cover note"}
      </button>
    </details>
  );
}

/**
 * One "Do you have this?" question. Yes opens a box for your answer in your own words.
 * Polish (one Claude call) rewrites it in your Master CV's style and suggests the job or
 * project it belongs under; you can edit the result before adding it.
 */
function QuestionItem({ question, onAnswered }: { question: Question; onAnswered: () => Promise<void> }) {
  const [saying, setSaying] = useState(false);
  const [fact, setFact] = useState("");
  const [polished, setPolished] = useState<Polished | null>(null);
  const [usePlace, setUsePlace] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send(answer: "yes" | "no") {
    setError("");
    try {
      const place = polished && usePlace ? polished.place : undefined;
      await api.answerQuestion(question.id, answer, answer === "yes" ? fact.trim() : undefined, place);
      await onAnswered();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't save that answer.");
    }
  }

  async function polish() {
    setError("");
    setBusy(true);
    try {
      const result = await api.polishAnswer(question.id, fact.trim());
      setPolished(result);
      setFact(result.text);   // editable before you add it
      setUsePlace(result.place !== "");
      announceChange();       // the top bar's Claude count
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't polish that answer.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li>
      <span>{question.question}</span>
      {saying ? (
        <form className="question-form" onSubmit={(event) => { event.preventDefault(); void send("yes"); }}>
          <label>
            {polished ? "Polished. Edit it if anything is off" : "Your answer, in your own words"}
            <textarea value={fact} rows={2} onChange={(event) => setFact(event.target.value)} autoFocus />
          </label>
          {polished && !polished.check.ok && (
            <span className="error-text small">Check this: {polished.check.problems.join(" ")}</span>
          )}
          {polished && polished.place && (
            <label className="check small">
              <input type="checkbox" checked={usePlace} onChange={(event) => setUsePlace(event.target.checked)} />
              <span>Add it as a bullet under <strong>{polished.place_label}</strong></span>
            </label>
          )}
          <span className="question-actions">
            <button type="submit" className="primary" disabled={!fact.trim() || busy}>Add fact</button>
            {!polished && (
              <button type="button" disabled={!fact.trim() || busy} onClick={() => void polish()}
                title="Claude rewrites it to match your Master CV. Uses 1 Claude call.">
                {busy ? "Polishing…" : "Polish (1 call)"}
              </button>
            )}
            <button type="button" className="quiet" onClick={() => { setSaying(false); setPolished(null); }}>Back</button>
          </span>
        </form>
      ) : (
        <span className="question-actions">
          <button onClick={() => setSaying(true)}>Yes</button>
          <button onClick={() => void send("no")}>No</button>
        </span>
      )}
      {error && <span className="error-text" role="alert">{error}</span>}
    </li>
  );
}