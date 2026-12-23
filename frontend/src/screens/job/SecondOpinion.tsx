import { useState } from "react";
import { api, type Review, type TailoredCV } from "../../api/client";

/**
 * A second opinion on the finished CV: one Claude call, only when you click. Each suggestion is a
 * line with better wording that has already passed the fact check; "Use this" puts it in as your
 * own edit, so you still decide. Nothing changes by itself.
 */
export function SecondOpinion({ jobId, tailored, onTailored }: { jobId: number; tailored: TailoredCV; onTailored: (cv: TailoredCV) => void }) {
  const [review, setReview] = useState<Review | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<string[]>([]); // line ids already used or dismissed

  async function ask() {
    setBusy(true);
    setError("");
    setDone([]);
    try {
      setReview(await api.review(jobId));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't get a second opinion.");
    } finally {
      setBusy(false);
    }
  }

  async function use(lineId: string, text: string) {
    try {
      onTailored(await api.lineAction(tailored.id, lineId, "edit", text));
      setDone([...done, lineId]);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't use that suggestion.");
    }
  }

  const open = review?.suggestions.filter((s) => !done.includes(s.line_id)) ?? [];
  return (
    <section className="panel second-opinion" aria-labelledby="opinion-title">
      <h2 id="opinion-title">Second opinion</h2>
      <p className="muted small">Claude reads the finished CV against the advert and your facts. Uses 1 of your daily calls. Nothing changes unless you click Use this.</p>
      <button disabled={busy} onClick={() => void ask()}>
        {busy ? "Reading your CV…" : review ? "Ask again (1 call)" : "Ask for one (1 call)"}
      </button>
      {error && <p className="error-text small" role="alert">{error}</p>}
      {review && (
        <>
          {review.comments.length > 0 && (
            <ul className="opinion-comments">
              {review.comments.map((c) => <li key={c}>{c}</li>)}
            </ul>
          )}
          {open.map((s) => (
            <div key={s.line_id} className="opinion-suggestion">
              <p className="muted small">{s.section}</p>
              <p className="opinion-old">{s.old_text}</p>
              <p className="opinion-new">{s.new_text}</p>
              <p className="muted small">{s.reason}</p>
              <div className="opinion-actions">
                <button className="quiet" onClick={() => setDone([...done, s.line_id])}>Dismiss</button>
                <button onClick={() => void use(s.line_id, s.new_text)}>Use this</button>
              </div>
            </div>
          ))}
          {review.suggestions.length === 0 && <p className="muted">No line changes. It looks good as it is.</p>}
          {review.dropped > 0 && (
            <p className="muted small">
              {review.dropped} {review.dropped === 1 ? "suggestion was" : "suggestions were"} dropped: {review.dropped === 1 ? "it claimed" : "they claimed"} things your facts don't show.
            </p>
          )}
        </>
      )}
    </section>
  );
}
