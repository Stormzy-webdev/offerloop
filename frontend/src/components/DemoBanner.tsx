import { REPO_URL } from "../api/demoMode";
import "./DemoBanner.css";

/** The hosted demo's one line at the top: what this is, and where the code lives. */
export function DemoBanner() {
  return (
    <p className="demo-banner">
      Demo with invented data. Nothing is saved.{" "}
      <a href={REPO_URL} target="_blank" rel="noreferrer">
        Code on GitHub
      </a>
      <span className="demo-banner-narrow"> Best viewed on a computer.</span>
    </p>
  );
}
