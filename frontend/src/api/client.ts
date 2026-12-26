/**
 * The ONLY module the screens use to talk to the backend.
 *
 * Every screen imports `api` and its types from here instead of using fetch() directly.
 * This file holds the types and small shared helpers; the fetch() calls are in ./backend.
 */

import type { InjectionFlag, Requirement } from "./types.gen";

export type { InjectionFlag, Requirement };

export interface Health {
  app: string;
  version: string;
  pid: number;
  token: string;
}

/** An error from the backend, with the message it sent. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// ---- Master CV -------------------------------------------------------------
// These mirror backend/offerloop/cv/facts.py and contact.py. They are small and
// stable, so they're written by hand; the large analysis reply types are
// generated from the Pydantic schema instead (step 1c).

export type FactKind = "profile" | "skill" | "job" | "bullet" | "project" | "education" | "extra";

export interface Fact {
  key: string;
  kind: FactKind;
  parent: string | null;
  proposed: boolean;
  text: string;
  label: string;
  items: string[];
  title: string;
  employer: string;
  institution: string;
  name: string;
  stack: string[];
  link: string;
  note: string;
  start: string;
  end: string;
}

export interface FactVersion {
  id: number;
  created_at: string;
  note: string;
  facts: Fact[];
}

export interface FactVersionSummary {
  id: number;
  created_at: string;
  note: string;
  fact_count: number;
}

export interface Contact {
  name: string;
  headline: string;
  email: string;
  phone: string;
  location: string;
  linkedin: string;
  github: string;
  portfolio: string;
}

// ---- Settings and usage ------------------------------------------------------

export type ModelChoice = "sonnet" | "haiku" | "opus";

export interface Settings {
  model: ModelChoice;
  daily_limit: number;
  weekly_goal_applications: number;
  weekly_goal_messages: number;
  theme: "dark" | "light";
  start_with_windows: boolean;
}

export interface Usage {
  used_today: number;
  limit: number;
  resets_at: string;
}

export interface ClaudeStatus {
  ok: boolean;
  message: string;
}

export interface BackupRow {
  name: string;
  made_at: string;
  size_kb: number;
  jobs: number | null;
}

export interface BackupInfo {
  latest: string | null;
  latest_at: string | null;
  count: number;
  folder: string;
}

export interface Reminder {
  on: boolean; // a Windows notification once a day, when something needs attention
}

export interface SystemStatus {
  can_quit: boolean; // false in developer mode, where the terminal stops the backend
}

// ---- Jobs and the Job screen -----------------------------------------------
// These mirror backend/offerloop/jobs.py, analyses.py, tailoring.py and
// jobview.py. The analysis reply parts (Requirement, InjectionFlag, ...)
// come from the generated types, so they always match the Pydantic schema.

export interface Job {
  id: number;
  created_at: string;
  raw_text: string;
  company: string | null;
  title: string | null;
  location: string | null;
  work_type: string | null;
  salary: string | null;
  date_posted: string | null;
  date_posted_basis: string | null;
  closing_date: string | null;
  contact_person: string | null;
  source: string | null;
  /** Link to the original advert ("" when the pasted text had none). */
  source_url: string;
  status: JobStatus;
  applied_at: string | null;
  follow_up_on: string | null;
  user_edits: string[];
  /** Private notes; never sent to Claude. */
  notes: string;
  /** The advert says silence by this date means no (agencies do). Null when it doesn't say. */
  silence_until: string | null;
}

/** Job fields the user may correct by hand (jobs.EDITABLE on the backend). */
export type EditableJobField =
  | "company" | "title" | "location" | "work_type" | "salary"
  | "date_posted" | "closing_date" | "contact_person" | "source" | "source_url";

/** One row of the Jobs rail: the job and its latest score (null until analysed). */
export interface JobListItem {
  job: Job;
  score: number | null;
  verdict: Verdict | null;
  follow_up_due: boolean;
  closes_in_days: number | null; // only for jobs not applied for yet
  title_guess: string | null; // a guess from the pasted text while the title is empty
}

// ---- Tracking: statuses after applying, follow-ups, the weekly goal ---------------
// Mirrors backend/offerloop/tracking.py.

export type JobStatus =
  | "saved" | "skipped" | "expired" | "applied" | "replied" | "interview" | "offer" | "rejected" | "no_reply" | "withdrawn";

/** Statuses you can pick once a job is applied for, in the order they're offered. */
export const AFTER_APPLYING: { value: JobStatus; label: string }[] = [
  { value: "applied", label: "Applied, waiting" },
  { value: "replied", label: "Screening / replied" },
  { value: "interview", label: "Interview" },
  { value: "offer", label: "Offer" },
  { value: "rejected", label: "Rejected" },
  { value: "no_reply", label: "No reply" },
  { value: "withdrawn", label: "Withdrawn" },
];

export const STATUS_LABEL: Record<JobStatus, string> = {
  saved: "To do",
  skipped: "Skipped",
  expired: "Expired",
  applied: "Applied",
  replied: "Screening",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
  no_reply: "No reply",
  withdrawn: "Withdrawn",
};

export interface FollowUp {
  contact_person: string | null; // for the copyable follow-up message
  job_id: number;
  title: string | null;
  company: string | null;
  due: string;
  applied_on: string | null;
}

export interface Summary {
  week_start: string;
  applied_this_week: number;
  weekly_goal: number;
  to_do: number;
  closing_soon: number;
  follow_ups: FollowUp[];
  /** Applied jobs whose agency window for "no reply means no" has passed: suggest closing. */
  silent: { job_id: number; title: string | null; company: string | null; since: string }[];
  applied_total: number;
  heard_back: number;
  interviews: number;
  messages_this_week: number; // "message sent" logged since Monday
  message_goal: number;
}

export interface Duplicate {
  job_id: number;
  title: string | null;
  company: string | null;
  status: string;
  reason: string;
}

export type AnalysisStatus = "queued" | "running" | "done" | "failed" | "cancelled";

export interface Analysis {
  id: number;
  job_id: number;
  status: AnalysisStatus;
  engine: string;
  model: string | null;
  fact_version_id: number;
  prompt_version: string;
  schema_version: string;
  error_kind: string | null;
  error_text: string | null;
  queued_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface QueueItem {
  analysis_id: number;
  job_id: number;
  title: string | null;
  company: string | null;
  status: AnalysisStatus;
}

export interface FreshnessInfo {
  label: "New" | "Recent" | "Old" | "Unknown";
  posted: string | null;
  basis: string | null;
  days_ago: number | null;
  closing: string | null;
  closing_in_days: number | null;
}

export interface PartScore {
  part: string;
  label: string;
  items: number;
  average: number;
  base_weight: number;
  weight: number;
  points: number;
}

export type Verdict = "Apply" | "Apply with changes" | "Skip";

export interface Score {
  total: number;
  uncapped: number;
  parts: PartScore[];
  dealbreakers: string[];
  verdict: Verdict;
  weights_version: string;
}

export interface ScoreView {
  score: Score;
  sentence: string;
  contact_chance: "Low" | "Fair" | "Good";
}

/** Another fact that holds something a blocked line is missing (a likely wrong citation). */
export interface SourceHint {
  key: string;
  label: string;
  covers: string[];
}

/** The result of checking one CV line against its facts. */
export interface LineCheck {
  ok: boolean;
  problems: string[];
  flags: string[];
  found_in: SourceHint[];
}

export type LineState = "proposed" | "accepted" | "rejected" | "edited";

export interface CVLine {
  id: string;
  section: string;
  text: string;
  proposed_text: string;
  original_text: string;
  fact_ids: string[];
  change_type: string;
  reason: string;
  state: LineState;
  check: LineCheck;
  override_at: string | null;
  pinned?: boolean; // "Keep this": never cut to fit two pages
}

export interface TailoredCV {
  id: number;
  job_id: number;
  analysis_id: number;
  fact_version_id: number;
  headline: string;
  headline_check: LineCheck;
  headline_state: "proposed" | "accepted" | "rejected"; // the PDF uses it only once accepted
  lines: CVLine[];
  updated_at: string;
}

export interface BestProjectView {
  fact_id: string;
  name: string;
  link: string;
  why: string;
  pitch: string;
  check: LineCheck;
  no_link: boolean;
}

export interface Question {
  id: number;
  question: string;
  answer: string | null;
}

/** Open questions from every job (reworded versions count as one) and the facts that came from an answer. */
export interface QuestionBoard {
  open: (Question & { asked: number })[];
  answered: Record<string, { question: string; thin: boolean }>; // by fact key; thin = a bare "Yes"
}

/** How the PDF reads when copied, the way an applicant tracking system reads it. */
export interface Readability {
  ok: boolean;
  problems: string[];
}

/** A CV PDF made for a job (backend/offerloop/exports.py). */
export interface Export {
  snapshot_id: number;
  file: string;
  pages: number;
  cut: string[];
  cut_line_ids?: (string | null)[]; // the CV line each cut text came from, in the same order as `cut`
  readability: Readability;
  created_at: string;
  last_page_fill: number; // how far down the last page the text reaches (0 empty, 1 full)
}

/** A message to the recruiter, drafted by Claude and fact-checked. Offerloop never sends it. */
export interface Outreach {
  contact_type: string;
  linkedin_search: string;
  note: string;
  check: LineCheck;
}

/** A saved answer to a question application forms keep asking. Starts empty; you fill it in. */
export interface BankAnswer {
  id: number;
  question: string;
  answer: string;
  position: number;
}

/** Someone you contact about a job. Added by hand: Offerloop never looks anyone up. */
export interface Person {
  id: number;
  job_id: number;
  name: string;
  role: string;
  link: string;
  note: string;
}

export interface SentMessage {
  id: number; // the event id, used to undo
  at: string;
  person_id: number | null;
}

export interface People {
  people: Person[];
  messages: SentMessage[]; // not undone, oldest first
}

export type PersonInput = Pick<Person, "name" | "role" | "link" | "note">;

/** One thing that happened to a job (the backend's event log). */
export interface JobEvent {
  id: number;
  type: string;
  at: string;
  data: Record<string, unknown>;
  undone_at: string | null;
}

/** A skill your saved jobs ask for that your Master CV doesn't show. */
export interface GapCount {
  name: string;
  jobs: number; // in how many jobs
  must_jobs: number; // in how many of those it was a must-have
}

export interface GroupStats {
  label: string;
  applications: number;
  known: number;
  replies: number;
  interviews: number;
  reply_rate: number | null; // null until the group has enough known outcomes
  enough: boolean;
}

export interface Advice {
  title: string;
  detail: string;
  numbers: string[];
}

/** The Stats screen, all calculated in code (backend tracking.stats). */
export interface Stats {
  applied_total: number;
  waiting: number;
  no_response: number;
  replies: number;
  interviews: number;
  offers: number;
  known_outcomes: number;
  outcomes_needed: number;
  reply_rate: number | null;
  interview_rate: number | null;
  weeks: { week_start: string; applications: number }[];
  by_source: GroupStats[];
  by_cv_version: GroupStats[];
  advice: Advice | null;
  thresholds: Record<string, number>;
  /** The 3-minute test: your own time from paste to sent. */
  jobs_measured: number;
  median_attention_seconds: number | null; // null until enough applications are measured
  under_target: number;
  attention_target_seconds: number;
  attention_jobs_needed: number;
}

/** A bullet in your facts that this tailored CV doesn't use. Add back puts it in as written. */
export interface LeftOut {
  key: string;
  owner: string;
  text: string;
  shows_build: boolean; // it says you built or coded something
  owner_in_cv: boolean; // false: the whole project is missing from this CV
}

/** Your typed answer rewritten by Claude as a CV bullet in your Master CV's style (one call, on click). */
export interface Polished {
  text: string;
  place: string; // the job or project key it belongs under, or empty
  place_label: string;
  check: LineCheck; // checked against what you typed
}

/** A second opinion on the finished CV (one Claude call, on click). Nothing is applied by itself. */
export interface Review {
  suggestions: { line_id: string; section: string; old_text: string; new_text: string; reason: string }[];
  comments: string[];
  dropped: number; // suggestions thrown away because they claimed things your facts don't show
}

/** One line of the "Before you send" checklist (backend domain/checklist.py). */
export interface CheckItem {
  id: string;
  severity: "fix" | "check" | "tip"; // fix = breaks a hard rule, check = fact check or PDF problem, tip = advice
  title: string;
  detail: string; // what is wrong and what to do; empty when passed
  passed: boolean;
  line_id: string | null; // the CV line to look at
  // One-click fix: edit_headline, accept_headline, accept_all, add_back:<fact key>, open_line:<line id>,
  // add_source:<line id>:<fact key>, fit_one_page.
  fix: string | null;
}

export interface JobView {
  cv_changed: boolean; // the Master CV was saved again after this analysis (and the banner isn't dismissed)
  cv_changes: string[]; // what changed, in words
  cv_changes_touch_cv: boolean; // a changed or removed fact is one this tailored CV used
  outreach: Outreach | null;
  cover_note: Outreach | null; // same shape as the recruiter message: the text is in `note`
  own_headline: string; // from your contact details
  checklist: CheckItem[]; // "Before you send": every check on the CV as it stands
  left_out: LeftOut[];
  cv_projects: { key: string; name: string }[]; // projects in this CV, in printed order
  job: Job;
  freshness: FreshnessInfo;
  duplicates: Duplicate[];
  analysis: Analysis | null;
  score: ScoreView | null;
  requirements: Requirement[];
  injection_flags: InjectionFlag[];
  tailored: TailoredCV | null;
  best_projects: BestProjectView[];
  questions: Question[];
  export: Export | null;
}

export type LineAction = "accept" | "reject" | "edit" | "override" | "add_source" | "pin" | "unpin";

/** A line is blocked when its fact check failed and nobody overrode it. */
export function isBlocked(line: CVLine): boolean {
  return !line.check.ok && line.override_at === null;
}

// The calls themselves live in ./backend. The hosted demo build swaps that one file for
// ./demoClient (see vite.config.ts), so no screen has to know which one it is talking to.
export { api } from "./backend";
