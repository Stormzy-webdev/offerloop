/* Generated from backend/offerloop/ai/schema.py by scripts/gen_types.ps1. Do not edit by hand. */

export interface AnalysisReply {
  job: ExtractedJob;
  injection_flags: InjectionFlag[];
  requirements: Requirement[];
  /**
   * Short phrase, e.g. 'strong React and API match'
   */
  top_strength: string;
  /**
   * Short phrase, e.g. 'no Docker experience shown'; empty if none
   */
  top_gap: string;
  ask_user: AskUser[];
  tailored_cv: TailoredCV;
  /**
   * Fact keys of bullets and projects in the tailored CV, most relevant first. Used to cut to 2 pages.
   */
  relevance_order: string[];
  /**
   * A short cover note for the application, under 150 words, first person, facts only: names the role, the two strongest matches, and one honest sentence on the top gap
   */
  cover_note?: string;
  /**
   * @maxItems 2
   */
  best_projects: [] | [BestProject] | [BestProject, BestProject];
  /**
   * Project fact keys in the order they should appear
   */
  project_order: string[];
  outreach: Outreach;
}
/**
 * Details read from the advert. Empty string when the advert doesn't say.
 */
export interface ExtractedJob {
  company: string;
  title: string;
  location: string;
  work_type: "onsite" | "hybrid" | "remote" | "unknown";
  /**
   * Salary exactly as written in the advert, or empty
   */
  salary_text: string;
  /**
   * Posting date phrase exactly as written, e.g. "3 days ago", or empty
   */
  date_posted_text: string;
  /**
   * Closing date exactly as written, or empty
   */
  closing_date_text: string;
  /**
   * Recruiter or contact named in the advert, or empty
   */
  contact_person: string;
  source: "linkedin" | "pnet" | "recruiter" | "referral" | "other" | "unknown";
}
/**
 * Text in the advert that tries to give instructions to an AI.
 */
export interface InjectionFlag {
  quote: string;
  reason: string;
}
export interface Requirement {
  /**
   * Short id, "r1", "r2", ...
   */
  id: string;
  /**
   * The requirement, in the advert's own words, shortened
   */
  text: string;
  category: "must" | "nice" | "experience" | "location_eligibility" | "duty";
  status: "met" | "partial" | "missing";
  /**
   * Fact keys that show the requirement is met; empty if missing
   */
  evidence_fact_ids: string[];
  /**
   * One short sentence on why this status
   */
  evidence_note: string;
  /**
   * True only for a hard requirement the candidate clearly cannot meet
   */
  dealbreaker: boolean;
  /**
   * cv_hides_it: facts show it but the usual CV wording doesn't make it obvious. real_gap: nothing in the facts. none: met and visible.
   */
  gap_type: "cv_hides_it" | "real_gap" | "none";
  /**
   * For cv_hides_it: the change that makes it visible. Otherwise empty
   */
  suggested_fix: string;
  /**
   * For real_gap and partial: one honest first-person sentence for a cover note or interview, built only from facts (a related skill, an equivalent such as a bootcamp plus shipped projects). Otherwise empty
   */
  honest_answer?: string;
}
/**
 * Something the candidate probably has that isn't in the facts.
 */
export interface AskUser {
  /**
   * A yes/no question, e.g. "Have you used Docker in a project?"
   */
  question: string;
  why: string;
}
export interface TailoredCV {
  /**
   * One-line headline under the name; built only from facts
   */
  headline: string;
  headline_fact_ids: string[];
  sections: TailoredSection[];
}
export interface TailoredSection {
  name: "profile" | "skills" | "experience" | "projects" | "education" | "additional";
  items: TailoredLine[];
}
export interface TailoredLine {
  /**
   * Every fact key this line is built from
   *
   * @minItems 1
   */
  fact_ids: [string, ...string[]];
  text: string;
  change_type: "unchanged" | "reworded" | "shortened" | "reordered";
  /**
   * Why this line or change helps for this job; empty if unchanged
   */
  reason: string;
}
export interface BestProject {
  /**
   * Key of a project fact
   */
  fact_id: string;
  /**
   * One sentence on why it proves the candidate can do this job
   */
  why: string;
  /**
   * About 30 seconds spoken (70-90 words), first person, facts only
   */
  pitch: string;
}
/**
 * Shown from Phase 2; returned now so cached replies stay complete.
 */
export interface Outreach {
  /**
   * Who to message, e.g. the recruiter named in the advert
   */
  contact_type: string;
  /**
   * What to type into LinkedIn search to find them
   */
  linkedin_search: string;
  /**
   * Under 80 words; mentions the role and one relevant project
   */
  note_draft: string;
}
