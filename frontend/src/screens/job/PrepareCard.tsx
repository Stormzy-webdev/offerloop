import type { JobView } from "../../api/client";

/**
 * For a job that has replied or reached interview: everything you'll want to say, pulled from
 * the analysis you already have. No Claude call. (Phase 4 adds likely questions.)
 */
export function PrepareCard({ view }: { view: JobView }) {
  const met = view.requirements.filter((r) => r.status === "met" && r.category !== "location_eligibility");
  const gaps = view.requirements.filter((r) => r.honest_answer && (r.gap_type === "real_gap" || r.status === "partial"));
  const duties = view.requirements.filter((r) => r.category === "duty");
  const pitches = view.best_projects.filter((p) => p.pitch.trim());
  if (met.length + gaps.length + pitches.length === 0) return null;

  return (
    <section className="panel prepare" aria-labelledby="prepare-title">
      <h2 id="prepare-title">Prepare for the interview</h2>

      {pitches.length > 0 && (
        <>
          <h3>Say it in 30 seconds</h3>
          {pitches.map((p) => (
            <details key={p.fact_id} className="project">
              <summary><span className="project-name">{p.name}</span><span className="muted">{p.why}</span></summary>
              <p className="pitch">{p.pitch}</p>
            </details>
          ))}
        </>
      )}

      {gaps.length > 0 && (
        <>
          <h3>If they ask about a gap</h3>
          <ul className="gap-list">
            {gaps.map((r) => (
              <li key={r.id}>
                <span className="gap-text">{r.text}</span>
                <span className="gap-answer"><span className="gap-answer-label">Say honestly</span> {r.honest_answer}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      {met.length > 0 && (
        <>
          <h3>What you can point to</h3>
          <ul className="gap-list">
            {met.map((r) => (
              <li key={r.id}>
                <span className="gap-text">{r.text}</span>
                {r.evidence_note && <span className="gap-fix">{r.evidence_note}</span>}
              </li>
            ))}
          </ul>
        </>
      )}

      {duties.length > 0 && (
        <>
          <h3>What the job involves</h3>
          <ul className="gap-list compact">
            {duties.map((r) => (
              <li key={r.id}>
                <span className="gap-text">{r.text}</span>
                <span className="gap-kind">{r.status === "met" ? "you've done it" : r.status === "partial" ? "partly" : "new to you"}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
