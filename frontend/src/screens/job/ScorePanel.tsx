import type { Requirement, ScoreView } from "../../api/client";

const VERDICT_CLASS: Record<string, string> = { Apply: "positive", "Apply with changes": "caution", Skip: "negative" };
const STATUS_TEXT: Record<Requirement["status"], string> = { met: "Met", partial: "Partly", missing: "Missing" };
const CATEGORY_TEXT: Record<Requirement["category"], string> = {
  must: "Must have",
  experience: "Experience",
  location_eligibility: "Location and eligibility",
  nice: "Nice to have",
  duty: "Duty (not scored)",
};

/**
 * The weighted bar: each part's width is its share of the score (its weight),
 * and the filled part of it is how well you meet it. The filled lengths add
 * up to the total, so the number is never a mystery.
 */
function WeightBar({ view }: { view: ScoreView }) {
  const parts = view.score.parts.filter((part) => part.weight > 0);
  return (
    <div className="weightbar" aria-hidden="true">
      {parts.map((part) => (
        <span key={part.part} className="weightbar-part" style={{ flexGrow: part.weight }}>
          <span className="weightbar-fill" style={{ width: `${part.average * 100}%` }} />
        </span>
      ))}
    </div>
  );
}

export function ScorePanel({ score: view, requirements }: { score: ScoreView; requirements: Requirement[] }) {
  const { score } = view;
  const capped = score.total < score.uncapped;

  return (
    <section className="panel score" aria-labelledby="score-title">
      <h2 id="score-title" className="visually-hidden">Score</h2>
      <div className="score-top">
        <span className="score-total num">{score.total}</span>
        <div>
          <span className={`verdict ${VERDICT_CLASS[score.verdict] ?? ""}`}>{score.verdict}</span>
          <span className="score-of">out of 100</span>
        </div>
      </div>
      <p className="score-sentence">{view.sentence}</p>

      <WeightBar view={view} />
      <details className="score-details">
      <summary>How the score is made</summary>
      <table className="parts">
        <caption className="visually-hidden">How the score is made</caption>
        <thead>
          <tr>
            <th scope="col">Part</th>
            <th scope="col" className="num">Points</th>
          </tr>
        </thead>
        <tbody>
          {score.parts.map((part) => (
            <tr key={part.part} className={part.items === 0 ? "empty" : ""}>
              <th scope="row">
                {part.label}
                <span className="muted">
                  {part.items === 0 ? " · none listed" : ` · ${part.items} ${part.items === 1 ? "item" : "items"}`}
                </span>
              </th>
              <td className="num">
                {part.points.toFixed(0)}
                <span className="muted"> / {part.weight.toFixed(0)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="weights-version muted">Scoring rules v{score.weights_version}</p>
      </details>
      {capped && (
        <p className="dealbreaker">
          Capped at {score.total} (was {score.uncapped}) because of a dealbreaker: {score.dealbreakers.join("; ")}.
        </p>
      )}

      <p className="chance">
        Chance of hearing back: <strong>{view.contact_chance}</strong>{" "}
        <abbr
          className="estimate"
          title="A rough guess from your score and how old the posting is. Not a prediction. Rules are in config/scoring.toml."
        >
          Estimate
        </abbr>
      </p>

      <details className="reqs">
        <summary>All requirements ({requirements.length})</summary>
        <ul>
          {requirements.map((req) => (
            <li key={req.id}>
              <span className={`req-status ${req.status}`}>{STATUS_TEXT[req.status]}</span>
              <span>
                {req.text}
                <span className="muted"> · {CATEGORY_TEXT[req.category]}</span>
                {req.evidence_note && <span className="req-note">{req.evidence_note}</span>}
              </span>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
