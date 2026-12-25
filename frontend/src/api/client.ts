/**
 * The ONLY module that talks to the backend.
 *
 * Every screen calls these functions instead of using fetch() directly.
 * In Phase 5 the static demo replaces this file's implementation with one
 * that reads bundled demo data, and no screen has to change.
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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    let message = response.statusText;
    try {
      const body: unknown = await response.json();
      if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
        message = body.detail;
      }
    } catch {
      // The body wasn't JSON; keep the status text.
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as T;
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

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) });

export const api = {
  health: () => request<Health>("/health"),

  getFacts: () => request<{ version: FactVersion | null }>("/cv/facts"),
  saveFacts: (facts: Fact[], note: string) =>
    request<FactVersion>("/cv/facts", { method: "PUT", ...json({ facts, note }) }),
  getFactVersions: () => request<FactVersionSummary[]>("/cv/versions"),
  getVersionChanges: (id: number) => request<string[]>(`/cv/versions/${id}/changes`),
  getQuestionBoard: () => request<QuestionBoard>("/cv/questions"),
  restoreVersion: (id: number) => request<FactVersion>(`/cv/versions/${id}/restore`, { method: "POST" }),
  getContact: () => request<Contact>("/cv/contact"),
  saveContact: (contact: Contact) => request<Contact>("/cv/contact", { method: "PUT", ...json(contact) }),

  getSettings: () => request<Settings>("/settings"),
  saveSettings: (settings: Settings) => request<Settings>("/settings", { method: "PUT", ...json(settings) }),
  getUsage: () => request<Usage>("/usage"),
  getClaudeStatus: () => request<ClaudeStatus>("/claude-status"),

  // The window says "still open" every 30 s; the launched backend stops a
  // few minutes after these stop (window closed), unless Claude is working.
  heartbeat: () => request<SystemStatus>("/heartbeat", { method: "POST" }),
  quitApp: () => request<{ ok: boolean }>("/system/quit", { method: "POST" }),
  getBackups: () => request<BackupInfo>("/backups"),
  listBackups: () => request<BackupRow[]>("/backups/list"),
  restoreBackup: (name: string) =>
    request<{ safety_copy: string }>(`/backups/${encodeURIComponent(name)}/restore`, { method: "POST", ...json({ confirm: "restore" }) }),
  backUpNow: () => request<BackupInfo>("/backups", { method: "POST" }),

  createJob: (rawText: string) =>
    request<{ job: Job; duplicates: Duplicate[]; already_saved: boolean }>("/jobs", { method: "POST", ...json({ raw_text: rawText }) }),
  listJobs: () => request<JobListItem[]>("/jobs"),
  getJob: (id: number) => request<JobView>(`/jobs/${id}`),
  editJob: (id: number, changes: Partial<Record<EditableJobField, string | null>>) =>
    request<Job>(`/jobs/${id}`, { method: "PATCH", ...json(changes) }),
  dismissCvChange: (id: number) => request<{ ok: boolean }>(`/jobs/${id}/cv-change/dismiss`, { method: "POST" }),
  getStats: () => request<Stats>("/insights/stats"),
  getSkillGaps: () => request<GapCount[]>("/insights/gaps"),
  addLine: (tailoredId: number, factKey: string) =>
    request<TailoredCV>(`/tailored/${tailoredId}/lines`, { method: "POST", ...json({ fact_key: factKey }) }),
  moveProject: (tailoredId: number, projectKey: string, direction: "up" | "down") =>
    request<TailoredCV>(`/tailored/${tailoredId}/projects/${encodeURIComponent(projectKey)}/move`, { method: "POST", ...json({ direction }) }),
  removeLine: (tailoredId: number, lineId: string) =>
    request<TailoredCV>(`/tailored/${tailoredId}/lines/${lineId}`, { method: "DELETE" }),
  getEvents: (jobId: number) => request<JobEvent[]>(`/jobs/${jobId}/events`),
  getPeople: (jobId: number) => request<People>(`/jobs/${jobId}/people`),
  addPerson: (jobId: number, body: PersonInput) => request<Person>(`/jobs/${jobId}/people`, { method: "POST", ...json(body) }),
  updatePerson: (id: number, body: PersonInput) => request<Person>(`/people/${id}`, { method: "PUT", ...json(body) }),
  deletePerson: (id: number) => request<{ ok: boolean }>(`/people/${id}`, { method: "DELETE" }),
  logMessage: (jobId: number, personId: number | null) => request<People>(`/jobs/${jobId}/messages`, { method: "POST", ...json({ person_id: personId }) }),
  undoMessage: (eventId: number) => request<{ ok: boolean }>(`/messages/${eventId}`, { method: "DELETE" }),
  getAnswers: () => request<BankAnswer[]>("/answers"),
  saveAnswer: (id: number, text: string) => request<BankAnswer>(`/answers/${id}`, { method: "PUT", ...json({ text }) }),
  addAnswer: (question: string) => request<BankAnswer>("/answers", { method: "POST", ...json({ question }) }),
  deleteAnswer: (id: number) => request<{ ok: boolean }>(`/answers/${id}`, { method: "DELETE" }),
  deleteJob: (id: number) => request<{ ok: boolean }>(`/jobs/${id}`, { method: "DELETE" }),
  saveNotes: (id: number, text: string) => request<Job>(`/jobs/${id}/notes`, { method: "PUT", ...json({ text }) }),
  /** Every job as a spreadsheet (a plain link: the browser downloads it). */
  applicationsCsvUrl: "/api/applications.csv",

  analyse: (jobId: number) => request<Analysis>(`/jobs/${jobId}/analyse`, { method: "POST" }),
  cancelAnalysis: (analysisId: number) => request<Analysis>(`/analyses/${analysisId}/cancel`, { method: "POST" }),
  getQueue: () => request<QueueItem[]>("/queue"),
  review: (jobId: number) => request<Review>(`/jobs/${jobId}/review`, { method: "POST" }),
  getManualPrompt: (jobId: number) => request<{ text: string }>(`/jobs/${jobId}/manual-prompt`),
  sendManualReply: (jobId: number, text: string) =>
    request<Analysis>(`/jobs/${jobId}/manual-reply`, { method: "POST", ...json({ text }) }),

  lineAction: (tailoredId: number, lineId: string, action: LineAction, text?: string) =>
    request<TailoredCV>(`/tailored/${tailoredId}/lines/${encodeURIComponent(lineId)}`, {
      method: "PATCH",
      ...json({ action, text: text ?? null }),
    }),
  headlineAction: (tailoredId: number, action: "accept" | "reject") =>
    request<TailoredCV>(`/tailored/${tailoredId}/headline`, { method: "PATCH", ...json({ action }) }),
  /** Write the headline yourself; it's fact-checked and used once it passes. */
  headlineEdit: (tailoredId: number, text: string) =>
    request<TailoredCV>(`/tailored/${tailoredId}/headline`, { method: "PATCH", ...json({ action: "edit", text }) }),
  acceptAll: (tailoredId: number) =>
    request<{ tailored: TailoredCV; left_blocked: number }>(`/tailored/${tailoredId}/accept-all`, { method: "POST" }),

  makePdf: (jobId: number, pages = 2) => request<Export>(`/jobs/${jobId}/pdf?pages=${pages}`, { method: "POST" }),
  /** Where the browser can open a made PDF (a plain link, so it opens in a new tab). */
  exportUrl: (file: string) => `/api/exports/${encodeURIComponent(file)}`,
  openExportsFolder: () => request<{ ok: boolean }>("/exports/open-folder", { method: "POST" }),
  markApplied: (jobId: number) => request<Job>(`/jobs/${jobId}/applied`, { method: "POST" }),
  undoApplied: (jobId: number) => request<Job>(`/jobs/${jobId}/applied`, { method: "DELETE" }),
  /** `restoreFollowUpOn` is only for Undo: it puts back the follow-up date a job had in Applied. */
  setStatus: (jobId: number, status: JobStatus, restoreFollowUpOn?: string | null) =>
    request<Job>(`/jobs/${jobId}/status`, { method: "PUT", ...json({ status, restore_follow_up_on: restoreFollowUpOn ?? null }) }),
  followUp: (jobId: number, action: "done" | "snooze") =>
    request<Job>(`/jobs/${jobId}/follow-up`, { method: "POST", ...json({ action }) }),
  getSummary: () => request<Summary>("/summary"),

  polishAnswer: (questionId: number, text: string) =>
    request<Polished>(`/fact-questions/${questionId}/polish`, { method: "POST", ...json({ text }) }),
  answerQuestion: (questionId: number, answer: "yes" | "no", factText?: string, place?: string) =>
    request<{ new_fact_key: string | null }>(`/fact-questions/${questionId}/answer`, {
      method: "POST",
      ...json({ answer, fact_text: factText ?? null, place: place || null }),
    }),
};
