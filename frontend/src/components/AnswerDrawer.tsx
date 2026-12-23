import { useEffect, useRef, useState } from "react";
import { api, type BankAnswer } from "../api/client";
import { answerHint } from "./answerHints";
import "./AnswerDrawer.css";

/**
 * Your saved answers (notice period, salary, why this role...), in a drawer you can
 * open from any screen. Fill each in once, then copy it into application forms.
 * Answers save when you click away. Offerloop never writes an answer for you.
 */
export function AnswerDrawer({ onClose }: { onClose: () => void }) {
  const [answers, setAnswers] = useState<BankAnswer[] | null>(null);
  const [adding, setAdding] = useState("");
  const [error, setError] = useState("");
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    api.getAnswers().then(setAnswers).catch(() => setError("Couldn't load your answers."));
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function addQuestion() {
    if (!adding.trim()) return;
    try {
      const created = await api.addAnswer(adding);
      setAnswers((current) => [...(current ?? []), created]);
      setAdding("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn't add that question.");
    }
  }

  async function remove(id: number) {
    await api.deleteAnswer(id).catch(() => undefined);
    setAnswers((current) => (current ?? []).filter((a) => a.id !== id));
  }

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Answer bank" onClick={(event) => event.stopPropagation()}>
        <header className="drawer-head">
          <h2>Answers</h2>
          <button className="quiet" ref={closeRef} onClick={onClose}>Close</button>
        </header>
        <p className="muted small">Fill each in once, then copy it into any application form.</p>
        {error && <p className="error-text" role="alert">{error}</p>}
        {answers === null && !error && <p className="muted">Loading…</p>}
        <ul className="drawer-list">
          {(answers ?? []).map((answer) => (
            <AnswerItem key={answer.id} answer={answer} onDelete={() => void remove(answer.id)} />
          ))}
        </ul>
        <form className="drawer-add" onSubmit={(event) => { event.preventDefault(); void addQuestion(); }}>
          <label>
            Add your own question
            <input value={adding} onChange={(event) => setAdding(event.target.value)} placeholder="e.g. Do you have a driver's licence?" maxLength={200} />
          </label>
          <button type="submit" disabled={!adding.trim()}>Add</button>
        </form>
      </aside>
    </div>
  );
}

function AnswerItem({ answer, onDelete }: { answer: BankAnswer; onDelete: () => void }) {
  const [text, setText] = useState(answer.answer);
  const [saved, setSaved] = useState(answer.answer);
  const [copied, setCopied] = useState(false);

  async function save() {
    if (text.trim() === saved) return;
    const result = await api.saveAnswer(answer.id, text).catch(() => null);
    if (result) setSaved(result.answer);
  }

  async function copy() {
    await navigator.clipboard.writeText(text.trim());
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  }

  return (
    <li className="drawer-item">
      <label htmlFor={`answer-${answer.id}`}>{answer.question}</label>
      <textarea
        id={`answer-${answer.id}`}
        value={text}
        rows={3}
        maxLength={5000}
        placeholder={answerHint(answer.question)}
        onChange={(event) => setText(event.target.value)}
        onBlur={() => void save()}
      />
      <div className="drawer-item-actions">
        <button disabled={!text.trim()} onClick={() => void copy()}>{copied ? "Copied" : "Copy"}</button>
        <button className="quiet" onClick={onDelete} title="Remove this question">Remove</button>
      </div>
    </li>
  );
}
