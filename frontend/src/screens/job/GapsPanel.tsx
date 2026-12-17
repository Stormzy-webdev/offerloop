import { useState } from "react";
import { announceChange } from "../../theme/theme";
import { api, type JobView, type Outreach, type Question, type Requirement } from "../../api/client";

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
        <p className="muted">Nothing. What you have is already visible.</p>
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
        <p className="muted">None found.</p>
      ) : (
        <ul className="gap-list compact">
          {gaps.map((req) => (
            <li key={req.id} title={req.evidence_note || undefined}>
              <span className="gap-text">{req.text}</span>
              <span className={`gap-kind ${req.category === "nice" || req.category === "duty" ? "" : "must"}`}>
                {req.gap_type === "real_gap" ? CATEGORY_TEXT[req.category] : "Partly"}
              </span>
              {req.honest_answer && (
                <span className="gap-answer">
                  <span className="gap-answer-label">Say honestly</span> {req.honest_answer}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      {view.questions.length > 0 && (
        <>
          <h3>Do you have these?</h3>
          <p className="muted small">A yes adds it to your Master CV as a new fact, used from the next analysis.</p>
          <ul className="questions">
            {view.questions.map((question) => (
              <QuestionItem key={question.id} question={question} onAnswered={onChanged} />
            ))}
          </ul>
        </>
      )}

      {view.best_projects.length > 0 && (
        <>
          <h3>Projects to talk about</h3>
          {view.best_projects.map((project) => (
            <details key={project.fact_id} className="project">
              <summary>
                <span className="project-name">{project.name}</span>
                <span className="muted">{project.why}</span>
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
    <>
      <h3>Message to the recruiter</h3>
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
    </>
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
    <>
      <h3>Cover note</h3>
      <blockquote className="note-draft">{note.note}</blockquote>
      {!note.check.ok && (
        <div className="notice caution">
          <strong>Check before sending:</strong>
          <ul>
            {note.check.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
          <span className="muted small">A tool named here as something you haven't used yet is fine. Anything else should come out.</span>
        </div>
      )}
      <button onClick={() => void copy()}>{copied ? "Copied" : "Copy cover note"}</button>
    </>
  );
}

function QuestionItem({ question, onAnswered }: { question: Question; onAnswered: () => Promise<void> }) {
  const [saying, setSaying] = useState(false);
  const [fact, setFact] = useState("");
  const [error, setError] = useState("");

  async function send(answer: "yes" | "no") {
    setError("");
    try {
      await api.answerQuestion(question.id, answer, answer === "yes" ? fact.trim() : undefined);
      await onAnswered();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't save that answer.");
    }
  }

  return (
    <li>
      <span>{question.question}</span>
      {saying ? (
        <form className="question-form" onSubmit={(event) => { event.preventDefault(); void send("yes"); }}>
          <label>
            Write it as one CV fact, in your own words
            <input value={fact} onChange={(event) => setFact(event.target.value)} autoFocus />
          </label>
          <button type="submit" className="primary" disabled={!fact.trim()}>Add fact</button>
          <button type="button" className="quiet" onClick={() => setSaying(false)}>Back</button>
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
