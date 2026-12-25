import { useState } from "react";
import { api, type Polished, type Question } from "../api/client";
import { announceChange } from "../theme/theme";
import "./QuestionItem.css";

/**
 * One "Do you have this?" question. Yes opens a box for your answer in your own words.
 * Polish (one Claude call) rewrites it in your Master CV's style and suggests the job or
 * project it belongs under; you can edit the result before adding it.
 */
export function QuestionItem({ question, onAnswered }: { question: Question; onAnswered: () => Promise<void> }) {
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
