/**
 * The hosted demo's stand-in for ./backend. The demo build swaps this file in (vite.config.ts).
 *
 * - Reads everything from public/demo/data.json, made by scripts/build_demo_data.py with the real backend.
 * - Keeps changes in memory, so a reload starts again.
 * - Calls no backend and no Claude.
 *
 * Scores and fact checks are NOT worked out here: the demo shows the ones the backend computed.
 * New wording is marked "not checked in the demo". What this file does redo is simple bookkeeping
 * (statuses, the week's counts, days until a date), so the screens stay consistent after a click.
 */

import type { Api } from "./backend";
import {
  AFTER_APPLYING,
  ApiError,
  isBlocked,
  type BackupInfo,
  type BackupRow,
  type BankAnswer,
  type CheckItem,
  type ClaudeStatus,
  type Contact,
  type CVLine,
  type Fact,
  type FactVersion,
  type FactVersionSummary,
  type GapCount,
  type Job,
  type JobEvent,
  type JobListItem,
  type JobStatus,
  type JobView,
  type LineCheck,
  type People,
  type Person,
  type QuestionBoard,
  type Settings,
  type Stats,
  type Summary,
  type TailoredCV,
  type Usage,
} from "./client";
import { DEMO_MESSAGE } from "./demoMode";

/** The shape of data.json. */
interface DemoData {
  meta: { anchor: string };
  settings: Settings;
  usage: Usage;
  contact: Contact;
  facts: { version: FactVersion };
  versions: FactVersionSummary[];
  version_changes: Record<string, string[]>;
  answers: BankAnswer[];
  summary: Summary;
  stats: Stats;
  gaps: GapCount[];
  question_board: QuestionBoard;
  backups: BackupInfo;
  backup_list: BackupRow[];
  jobs: JobListItem[];
  job_views: Record<string, JobView>;
  events: Record<string, JobEvent[]>;
  people: Record<string, People & { people: Person[] }>;
  pdfs: Record<string, string>;
}

/** The working copy, plus an untouched one to look up the backend's original checks. */
interface Store {
  data: DemoData;
  original: DemoData;
  lastId: number; // for anything created in the demo
}

const NOT_CHECKED = "Not checked in the demo";
const passed = (flags: string[] = []): LineCheck => ({ ok: true, problems: [], flags, found_in: [] });

/** The last item that matches, or -1 (Array.findLastIndex is newer than the project's TypeScript target). */
function lastIndex<T>(items: T[], matches: (item: T) => boolean): number {
  for (let i = items.length - 1; i >= 0; i -= 1) if (matches(items[i]!)) return i;
  return -1;
}

// ---- Dates -----------------------------------------------------------------------------------

const pad = (n: number) => String(n).padStart(2, "0");
/** A local date as "2026-01-31". */
const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const today = () => isoDay(new Date());
const nowStamp = () => new Date().toISOString();

/** Plain calendar arithmetic on "YYYY-MM-DD" (done in UTC so summer time can't move a day). */
function addDays(day: string, n: number): string {
  return new Date(Date.parse(`${day}T00:00:00Z`) + n * 86_400_000).toISOString().slice(0, 10);
}
const daysBetween = (from: string, to: string) => Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
const localDay = (stamp: string) => isoDay(new Date(stamp));
function mondayOf(day: string): string {
  const weekday = new Date(`${day}T00:00:00Z`).getUTCDay(); // 0 = Sunday
  return addDays(day, -((weekday + 6) % 7));
}

/** A whole string that is a date or a timestamp. Dates inside sentences are left alone. */
const DATE = /^\d{4}-\d{2}-\d{2}(T[\d:.]+(Z|[+-]\d{2}:\d{2})?)?$/;

/**
 * Move every date in the pack by whole weeks towards the visitor's today, so Monday stays Monday
 * and nothing lands in the future.
 */
function shiftDates<T>(value: T, days: number): T {
  if (typeof value === "string") return (DATE.test(value) ? addDays(value.slice(0, 10), days) + value.slice(10) : value) as T;
  if (Array.isArray(value)) return value.map((item) => shiftDates(item, days)) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, shiftDates(item, days)])) as T;
  }
  return value;
}

// ---- Loading ---------------------------------------------------------------------------------

let loading: Promise<Store> | null = null;

async function read(): Promise<Store> {
  // A relative address, so it also works under a sub-path such as /offerloop/.
  const response = await fetch(`${import.meta.env.BASE_URL}demo/data.json`);
  if (!response.ok) throw new ApiError(response.status, "Couldn't load the demo data. Reload the page.");
  const raw = (await response.json()) as DemoData;
  const weeks = Math.floor(daysBetween(raw.meta.anchor, today()) / 7);
  const data = shiftDates(raw, weeks * 7);
  data.usage.resets_at = `${addDays(today(), 1)}T00:00:00`;
  return { data, original: structuredClone(data), lastId: 100_000 };
}

function store(): Promise<Store> {
  loading ??= read().catch((failure: unknown) => {
    loading = null; // try again on the next call
    throw failure;
  });
  return loading;
}

/** For tests: forget every change. */
export function resetDemo(): void {
  loading = null;
}

/**
 * Run `work` on the in-memory data and hand back a copy of the result. A copy, because React only
 * re-draws when it gets a new object, and a screen must not be able to change the store by accident.
 */
async function use<T>(work: (s: Store) => T): Promise<T> {
  return structuredClone(work(await store()));
}

/** For anything that would call Claude. */
async function needsClaude(): Promise<never> {
  throw new ApiError(403, DEMO_MESSAGE);
}

// ---- Looking things up -----------------------------------------------------------------------

function fail(message: string, status = 400): never {
  throw new ApiError(status, message);
}

function viewOf(s: Store, id: number): JobView {
  return s.data.job_views[String(id)] ?? fail("Job not found.", 404);
}

function record(s: Store, jobId: number, type: string, data: Record<string, unknown> = {}): number {
  const id = ++s.lastId;
  (s.data.events[String(jobId)] ??= []).push({ id, type, at: nowStamp(), data, undone_at: null });
  return id;
}

function peopleOf(s: Store, jobId: number) {
  return (s.data.people[String(jobId)] ??= { people: [], messages: [] });
}

// ---- Counts and days, worked out from today --------------------------------------------------

const isApplied = (job: Job) => AFTER_APPLYING.some((a) => a.value === job.status);
const followUpDue = (job: Job) => !job.silence_until && job.status === "applied" && job.follow_up_on !== null && job.follow_up_on <= today();
const closesIn = (job: Job) => (job.closing_date ? daysBetween(today(), job.closing_date) : null);

function freshView(view: JobView): JobView {
  const f = view.freshness;
  f.days_ago = f.posted ? daysBetween(f.posted, today()) : null;
  f.closing_in_days = closesIn(view.job);
  return view;
}

/** The job rail: to-do jobs first, newest posting on top (the same order as the backend's job_list). */
function jobList(s: Store): JobListItem[] {
  const rows = new Map(s.data.jobs.map((item) => [item.job.id, item]));
  const items = Object.values(s.data.job_views).map(({ job }) => {
    const row = rows.get(job.id);
    return {
      job,
      score: row?.score ?? null,
      verdict: row?.verdict ?? null,
      follow_up_due: followUpDue(job),
      closes_in_days: job.status === "saved" ? closesIn(job) : null,
      title_guess: job.title ? null : (row?.title_guess ?? null),
    };
  });
  const posted = (job: Job) => job.date_posted ?? job.created_at.slice(0, 10);
  return items.sort(
    (a, b) =>
      Number(a.job.status !== "saved") - Number(b.job.status !== "saved") ||
      posted(b.job).localeCompare(posted(a.job)) ||
      b.job.id - a.job.id,
  );
}

function summary(s: Store): Summary {
  const now = today();
  const monday = mondayOf(now);
  const jobs = Object.values(s.data.job_views).map((v) => v.job);
  const applied = jobs.filter(isApplied);
  const toDo = jobs.filter((job) => job.status === "saved");
  const about = (job: Job) => ({ job_id: job.id, title: job.title, company: job.company });
  return {
    week_start: monday,
    applied_this_week: applied.filter((job) => job.applied_at && localDay(job.applied_at) >= monday).length,
    weekly_goal: s.data.settings.weekly_goal_applications,
    to_do: toDo.length,
    closing_soon: toDo.filter((job) => {
      const days = closesIn(job);
      return days !== null && days >= 0 && days <= 3;
    }).length,
    follow_ups: jobs
      .filter(followUpDue)
      .sort((a, b) => (a.follow_up_on ?? "").localeCompare(b.follow_up_on ?? ""))
      .map((job) => ({
        ...about(job),
        contact_person: job.contact_person,
        due: job.follow_up_on ?? "",
        applied_on: job.applied_at ? localDay(job.applied_at) : null,
      })),
    silent: jobs
      .filter((job) => job.status === "applied" && job.silence_until !== null && job.silence_until <= now)
      .map((job) => ({ ...about(job), since: job.silence_until ?? "" })),
    applied_total: applied.length,
    heard_back: applied.filter((job) => ["replied", "interview", "offer", "rejected"].includes(job.status)).length,
    interviews: applied.filter((job) => job.status === "interview" || job.status === "offer").length,
    messages_this_week: Object.values(s.data.people)
      .flatMap((p) => p.messages)
      .filter((m) => localDay(m.at) >= monday).length,
    message_goal: s.data.settings.weekly_goal_messages,
  };
}

// ---- The tailored CV -------------------------------------------------------------------------

function findCv(s: Store, tailoredId: number): { view: JobView; cv: TailoredCV } {
  const view = Object.values(s.data.job_views).find((v) => v.tailored?.id === tailoredId);
  return view?.tailored ? { view, cv: view.tailored } : fail("That CV wasn't found.", 404);
}

const originalLine = (s: Store, jobId: number, lineId: string) =>
  s.original.job_views[String(jobId)]?.tailored?.lines.find((line) => line.id === lineId);

/**
 * The checklist was worked out by the backend for the CV as it was. Tick off the items whose
 * one-click fix is now done; the rest stay as they were.
 */
function updateChecklist(s: Store, view: JobView): void {
  const cv = view.tailored;
  if (!cv) return;
  const before = s.original.job_views[String(view.job.id)]?.checklist ?? [];
  const nothingProposed = cv.lines.every((line) => line.state !== "proposed");
  const nothingBlocked = cv.lines.every((line) => !isBlocked(line));
  view.checklist = before.map((item): CheckItem => {
    const done =
      (item.fix === "accept_all" && nothingProposed) ||
      (item.fix === "accept_headline" && cv.headline_state === "accepted") ||
      (item.id === "blocked_lines" && nothingBlocked);
    return done ? { ...item, passed: true, detail: "", fix: null } : item;
  });
}

function saved(s: Store, view: JobView): TailoredCV {
  const cv = view.tailored ?? fail("That CV wasn't found.", 404);
  cv.updated_at = nowStamp();
  updateChecklist(s, view);
  return cv;
}

/** The job or project a fact sits under, following sub-bullets upwards. */
function ownerOf(facts: Fact[], keys: string[]): Fact | undefined {
  const byKey = new Map(facts.map((f) => [f.key, f]));
  for (const key of keys) {
    let fact = byKey.get(key);
    while (fact && fact.kind !== "job" && fact.kind !== "project") fact = fact.parent ? byKey.get(fact.parent) : undefined;
    if (fact) return fact;
  }
  return undefined;
}

/** The projects in the order their lines come, which is the order the PDF prints them. */
function cvProjects(s: Store, cv: TailoredCV): { key: string; name: string }[] {
  const found = new Map<string, string>();
  for (const line of cv.lines) {
    if (line.section !== "projects") continue;
    const owner = ownerOf(s.data.facts.version.facts, line.fact_ids);
    if (owner?.kind === "project") found.set(owner.key, owner.name);
  }
  return [...found].map(([key, name]) => ({ key, name }));
}

// ---- Master CV -------------------------------------------------------------------------------

function newVersion(s: Store, facts: Fact[], note: string, changes: string[]): FactVersion {
  const id = Math.max(...s.data.versions.map((v) => v.id)) + 1;
  const version: FactVersion = { id, created_at: nowStamp(), note, facts };
  s.data.facts.version = version;
  s.data.versions.unshift({ id, created_at: version.created_at, note, fact_count: facts.length });
  s.data.version_changes[String(id)] = changes;
  // Tailored CVs were made from the earlier version: show the same banner the app shows.
  for (const view of Object.values(s.data.job_views)) {
    if (view.tailored) {
      view.cv_changed = true;
      view.cv_changes = changes;
    }
  }
  return version;
}

/** Take an answered question off the Master CV card and off every job. */
function dropQuestion(s: Store, id: number): void {
  s.data.question_board.open = s.data.question_board.open.filter((q) => q.id !== id);
  for (const view of Object.values(s.data.job_views)) view.questions = view.questions.filter((q) => q.id !== id);
}

// ---- The calls -------------------------------------------------------------------------------

export const api: Api = {
  health: async () => ({ app: "Offerloop", version: "demo", pid: 0, token: "" }),

  getFacts: () => use((s) => s.data.facts),
  saveFacts: (facts, note) =>
    use((s) => structuredClone(newVersion(s, structuredClone(facts), note, ["Edited in the demo"]))),
  getFactVersions: () => use((s) => s.data.versions),
  getVersionChanges: (id) => use((s) => s.data.version_changes[String(id)] ?? []),
  getQuestionBoard: () => use((s) => s.data.question_board),
  // The data pack keeps only the newest version's facts, so there is nothing older to bring back.
  restoreVersion: async () => fail("The demo doesn't keep old versions to restore."),
  getContact: () => use((s) => s.data.contact),
  saveContact: (contact) => use((s) => (s.data.contact = structuredClone(contact))),

  getSettings: () => use((s) => s.data.settings),
  saveSettings: (settings) => use((s) => (s.data.settings = { ...settings, start_with_windows: false })),
  getUsage: () => use((s) => ({ ...s.data.usage, limit: s.data.settings.daily_limit })),
  getClaudeStatus: async (): Promise<ClaudeStatus> => ({ ok: true, message: DEMO_MESSAGE }),

  // There is no program to keep alive, quit or back up.
  heartbeat: async () => ({ can_quit: false }),
  quitApp: async () => ({ ok: true }),
  getReminder: async () => ({ on: false }),
  setReminder: async () => ({ on: false }),
  getBackups: () => use((s) => s.data.backups),
  listBackups: () => use((s) => s.data.backup_list),
  restoreBackup: async () => fail("There are no backups in the demo."),
  backUpNow: () => use((s) => s.data.backups),

  createJob: (rawText) =>
    use((s) => {
      const same = Object.values(s.data.job_views).find((v) => v.job.raw_text.trim() === rawText.trim());
      if (same) return { job: same.job, duplicates: [], already_saved: true };
      const id = Math.max(0, ...Object.keys(s.data.job_views).map(Number)) + 1;
      const job: Job = {
        id, created_at: nowStamp(), raw_text: rawText, company: null, title: null, location: null, work_type: null,
        salary: null, date_posted: null, date_posted_basis: null, closing_date: null, contact_person: null, source: null,
        source_url: "", status: "saved", applied_at: null, follow_up_on: null, user_edits: [], notes: "", silence_until: null,
      };
      s.data.job_views[String(id)] = {
        job, freshness: { label: "Unknown", posted: null, basis: null, days_ago: null, closing: null, closing_in_days: null },
        duplicates: [], analysis: null, score: null, requirements: [], injection_flags: [], tailored: null, best_projects: [],
        questions: [], export: null, cv_changed: false, cv_changes: [], cv_changes_touch_cv: false, outreach: null,
        cover_note: null, own_headline: s.data.contact.headline, checklist: [], left_out: [], cv_projects: [],
      };
      // Nothing has read the advert, so the rail shows its first line.
      const firstLine = rawText.trim().split("\n")[0]?.slice(0, 70) ?? "";
      s.data.jobs.push({ job, score: null, verdict: null, follow_up_due: false, closes_in_days: null, title_guess: firstLine });
      record(s, id, "saved");
      return { job, duplicates: [], already_saved: false };
    }),
  listJobs: () => use(jobList),
  getJob: (id) => use((s) => freshView(viewOf(s, id))),
  editJob: (id, changes) =>
    use((s) => {
      const job = viewOf(s, id).job;
      Object.assign(job, changes, "source_url" in changes ? { source_url: changes.source_url ?? "" } : {});
      job.user_edits = [...new Set([...job.user_edits, ...Object.keys(changes)])].sort();
      return job;
    }),
  dismissCvChange: (id) =>
    use((s) => {
      viewOf(s, id).cv_changed = false;
      return { ok: true };
    }),
  getStats: () => use((s) => s.data.stats),
  getSkillGaps: () => use((s) => s.data.gaps),

  addLine: (tailoredId, factKey) =>
    use((s) => {
      const { view, cv } = findCv(s, tailoredId);
      const facts = s.data.facts.version.facts;
      const fact = facts.find((f) => f.key === factKey);
      const owner = ownerOf(facts, [factKey]);
      if (!fact || !owner) fail("That bullet isn't in this CV's facts.");
      const section = owner.kind === "job" ? "experience" : "projects";
      const number = 1 + Math.max(0, ...cv.lines.map((line) => Number(line.id.slice(1)) || 0));
      const line: CVLine = {
        id: `l${number}`, section, text: fact.text, proposed_text: fact.text, original_text: fact.text,
        fact_ids: [factKey], change_type: "added", reason: "Added back by you.", state: "accepted",
        check: passed(), override_at: null, pinned: false,
      };
      // After the last line of the same job or project; failing that, at the end of its section.
      const sameOwner = lastIndex(cv.lines, (l) => ownerOf(facts, l.fact_ids)?.key === owner.key);
      const sameSection = lastIndex(cv.lines, (l) => l.section === section);
      const at = sameOwner >= 0 ? sameOwner : sameSection >= 0 ? sameSection : cv.lines.length - 1;
      cv.lines.splice(at + 1, 0, line);
      view.left_out = view.left_out.filter((item) => item.key !== factKey);
      view.cv_projects = cvProjects(s, cv);
      return saved(s, view);
    }),
  moveProject: (tailoredId, projectKey, direction) =>
    use((s) => {
      const { view, cv } = findCv(s, tailoredId);
      const order = cvProjects(s, cv).map((p) => p.key);
      const at = order.indexOf(projectKey);
      const other = direction === "up" ? at - 1 : at + 1;
      if (at < 0 || other < 0 || other >= order.length) return cv;
      [order[at], order[other]] = [order[other]!, order[at]!];
      const rank = (line: CVLine) => order.indexOf(ownerOf(s.data.facts.version.facts, line.fact_ids)?.key ?? "");
      // Sort the project lines and put them back into the places project lines already had.
      const sorted = cv.lines.filter((l) => l.section === "projects").sort((a, b) => rank(a) - rank(b));
      cv.lines = cv.lines.map((line) => (line.section === "projects" ? sorted.shift()! : line));
      view.cv_projects = cvProjects(s, cv);
      return saved(s, view);
    }),
  removeLine: (tailoredId, lineId) =>
    use((s) => {
      const { view, cv } = findCv(s, tailoredId);
      const line = cv.lines.find((l) => l.id === lineId);
      if (!line || line.change_type !== "added") fail("Only a bullet you added back can be removed.");
      cv.lines = cv.lines.filter((l) => l !== line);
      const before = s.original.job_views[String(view.job.id)]?.left_out ?? [];
      view.left_out = before.filter((item) => !cv.lines.some((l) => l.fact_ids.includes(item.key)));
      view.cv_projects = cvProjects(s, cv);
      return saved(s, view);
    }),

  getEvents: (jobId) => use((s) => s.data.events[String(jobId)] ?? []),
  getPeople: (jobId) => use((s) => peopleOf(s, jobId)),
  addPerson: (jobId, body) =>
    use((s) => {
      if (!body.name.trim()) fail("A person needs a name.");
      const person: Person = { ...body, id: ++s.lastId, job_id: jobId };
      peopleOf(s, jobId).people.push(person);
      return person;
    }),
  updatePerson: (id, body) =>
    use((s) => {
      const person = Object.values(s.data.people).flatMap((p) => p.people).find((p) => p.id === id);
      return person ? Object.assign(person, body) : fail("Person not found.", 404);
    }),
  deletePerson: (id) =>
    use((s) => {
      for (const list of Object.values(s.data.people)) list.people = list.people.filter((p) => p.id !== id);
      return { ok: true };
    }),
  logMessage: (jobId, personId) =>
    use((s) => {
      const id = record(s, jobId, "message_sent", { person_id: personId });
      peopleOf(s, jobId).messages.push({ id, at: nowStamp(), person_id: personId });
      return peopleOf(s, jobId);
    }),
  undoMessage: (eventId) =>
    use((s) => {
      for (const list of Object.values(s.data.people)) list.messages = list.messages.filter((m) => m.id !== eventId);
      for (const event of Object.values(s.data.events).flat()) if (event.id === eventId) event.undone_at = nowStamp();
      return { ok: true };
    }),

  getAnswers: () => use((s) => s.data.answers),
  saveAnswer: (id, text) =>
    use((s) => {
      const answer = s.data.answers.find((a) => a.id === id) ?? fail("Answer not found.", 404);
      answer.answer = text.trim();
      return answer;
    }),
  addAnswer: (question) =>
    use((s) => {
      if (!question.trim()) fail("A question needs some text.");
      const position = 1 + Math.max(0, ...s.data.answers.map((a) => a.position));
      const answer: BankAnswer = { id: ++s.lastId, question: question.trim(), answer: "", position };
      s.data.answers.push(answer);
      return answer;
    }),
  deleteAnswer: (id) =>
    use((s) => {
      s.data.answers = s.data.answers.filter((a) => a.id !== id);
      return { ok: true };
    }),
  deleteJob: (id) =>
    use((s) => {
      if (isApplied(viewOf(s, id).job)) fail("Jobs you applied for stay in your history. Change the status instead.");
      delete s.data.job_views[String(id)];
      s.data.jobs = s.data.jobs.filter((item) => item.job.id !== id);
      delete s.data.events[String(id)];
      delete s.data.people[String(id)];
      return { ok: true };
    }),
  saveNotes: (id, text) =>
    use((s) => {
      const job = viewOf(s, id).job;
      job.notes = text.trim();
      return job;
    }),
  applicationsCsvUrl: "", // Settings hides the export row in the demo

  analyse: needsClaude,
  cancelAnalysis: needsClaude,
  getQueue: async () => [],
  review: needsClaude,
  getManualPrompt: needsClaude,
  sendManualReply: needsClaude,

  lineAction: (tailoredId, lineId, action, text) =>
    use((s) => {
      const { view, cv } = findCv(s, tailoredId);
      const line = cv.lines.find((l) => l.id === lineId) ?? fail("Line not found.", 404);
      const first = originalLine(s, view.job.id, lineId);
      if (action === "pin" || action === "unpin") {
        line.pinned = action === "pin";
      } else if (action === "accept") {
        // Work it out on a copy, so a refused accept leaves the line as it was.
        const next = line.state === "rejected"
          ? { ...line, text: line.proposed_text, check: structuredClone(first?.check ?? passed()) }
          : line;
        if (isBlocked(next)) fail("This line is blocked by the fact check. Edit it, keep the original, or override.");
        Object.assign(line, next, { state: "accepted" });
      } else if (action === "reject") {
        line.text = line.original_text;
        line.state = "rejected";
        line.check = passed(); // the facts' own wording
        line.override_at = null;
      } else if (action === "edit") {
        const wording = text?.trim();
        if (!wording) fail("The edited line is empty.");
        const known = wording === line.original_text ? passed() : wording === first?.proposed_text ? first.check : null;
        // Unknown wording can't be checked here, so a blocked line stays blocked until you override it.
        line.check = known
          ? structuredClone(known)
          : line.check.ok
            ? passed([NOT_CHECKED])
            : { ok: false, problems: [`${NOT_CHECKED}. Override to use your wording.`], flags: [], found_in: [] };
        line.text = wording;
        line.state = "edited";
        line.override_at = null;
      } else if (action === "add_source") {
        // The backend already listed what each of these facts covers; drop those problems.
        const hint = line.check.found_in.find((h) => h.key === text) ?? fail("That fact doesn't exist in this CV version.");
        line.fact_ids.push(hint.key);
        line.check.problems = line.check.problems.filter((problem) => !hint.covers.some((term) => problem.startsWith(`'${term}'`)));
        line.check.found_in = line.check.found_in.filter((h) => h !== hint);
        line.check.ok = line.check.problems.length === 0;
      } else if (action === "override") {
        if (line.check.ok) fail("This line isn't blocked.");
        line.override_at = nowStamp();
        if (line.state === "proposed") line.state = "accepted";
        record(s, view.job.id, "factcheck_override");
      }
      return saved(s, view);
    }),
  headlineAction: (tailoredId, action) =>
    use((s) => {
      const { view, cv } = findCv(s, tailoredId);
      if (action === "accept" && !cv.headline_check.ok) {
        fail("This headline names something your facts don't show. Keep your own headline instead.");
      }
      cv.headline_state = action === "accept" ? "accepted" : "rejected";
      return saved(s, view);
    }),
  headlineEdit: (tailoredId, text) =>
    use((s) => {
      const { view, cv } = findCv(s, tailoredId);
      if (!text.trim()) fail("The headline is empty.");
      const known = s.original.job_views[String(view.job.id)]?.tailored;
      cv.headline = text.trim();
      cv.headline_check = cv.headline === known?.headline ? structuredClone(known.headline_check) : passed([NOT_CHECKED]);
      cv.headline_state = "accepted";
      return saved(s, view);
    }),
  acceptAll: (tailoredId) =>
    use((s) => {
      const { view, cv } = findCv(s, tailoredId);
      let left = 0;
      for (const line of cv.lines) {
        if (line.state !== "proposed") continue;
        if (isBlocked(line)) left += 1;
        else line.state = "accepted";
      }
      if (cv.headline_state === "proposed" && cv.headline_check.ok) cv.headline_state = "accepted";
      return { tailored: saved(s, view), left_blocked: left };
    }),

  // The demo can't print a new PDF, so it hands back the sample made for this job.
  makePdf: (jobId) =>
    use((s) => {
      const view = viewOf(s, jobId);
      const sample = s.original.job_views[String(jobId)]?.export ?? fail("The demo has no sample PDF for this job.");
      view.export = { ...structuredClone(sample), snapshot_id: ++s.lastId, created_at: nowStamp() };
      record(s, jobId, "pdf_made", { pages: view.export.pages });
      return view.export;
    }),
  exportUrl: (file) => `${import.meta.env.BASE_URL}demo/pdf/${encodeURIComponent(file)}`,
  openExportsFolder: async () => fail("There's no exports folder in the demo."),

  markApplied: (jobId) =>
    use((s) => {
      const view = viewOf(s, jobId);
      const job = view.job;
      if (isApplied(job)) fail("This job is already marked as applied.");
      if (!view.export) fail("Make the PDF first, so Offerloop can keep a copy of the CV you sent.");
      record(s, jobId, "applied", { previous_status: job.status });
      job.status = "applied";
      job.applied_at = nowStamp();
      job.follow_up_on = addDays(today(), 7);
      return job;
    }),
  undoApplied: (jobId) =>
    use((s) => {
      const job = viewOf(s, jobId).job;
      if (job.status !== "applied") fail("Set the status back to Applied before undoing.");
      const events = s.data.events[String(jobId)] ?? [];
      const event = events[lastIndex(events, (e) => e.type === "applied" && e.undone_at === null)];
      if (event) event.undone_at = nowStamp();
      job.status = (event?.data.previous_status as JobStatus | undefined) ?? "saved";
      job.applied_at = null;
      job.follow_up_on = null;
      return job;
    }),
  setStatus: (jobId, status, restoreFollowUpOn) =>
    use((s) => {
      const job = viewOf(s, jobId).job;
      const old = job.status;
      if (status === old) return job;
      const nowApplied = AFTER_APPLYING.some((a) => a.value === status);
      if (status === "applied" && !isApplied(job)) fail("Use Mark applied, so Offerloop keeps a copy of the CV you sent.");
      if (nowApplied && !isApplied(job)) fail("Mark the job as applied first.");
      if (!nowApplied && isApplied(job)) fail("This job is already applied for. Use Undo on Mark applied instead.");
      job.follow_up_on = status === "applied" ? (job.follow_up_on ?? restoreFollowUpOn ?? null) : null;
      job.status = status;
      record(s, jobId, "status", { from: old, to: status });
      return job;
    }),
  followUp: (jobId, action) =>
    use((s) => {
      const job = viewOf(s, jobId).job;
      if (job.status !== "applied" || job.follow_up_on === null) fail("There's no follow-up waiting for this job.");
      job.follow_up_on = action === "done" ? null : addDays(today(), 3);
      record(s, jobId, action === "done" ? "followed_up" : "follow_up_snoozed");
      return job;
    }),
  getSummary: () => use(summary),

  polishAnswer: needsClaude,
  answerQuestion: (questionId, answer, factText, place) =>
    use((s) => {
      const question = s.data.question_board.open.find((q) => q.id === questionId)
        ?? Object.values(s.data.job_views).flatMap((v) => v.questions).find((q) => q.id === questionId)
        ?? fail("Question not found.", 404);
      let key: string | null = null;
      if (answer === "yes") {
        const text = factText?.trim() || fail("Write what you did as a CV line.");
        const facts = structuredClone(s.data.facts.version.facts);
        const owner = facts.find((f) => f.key === place && (f.kind === "job" || f.kind === "project"));
        key = owner ? `${owner.key}.demo${++s.lastId}` : `extra.demo${++s.lastId}`;
        const empty: Fact = {
          key, kind: "extra", parent: null, proposed: false, text, label: "Confirmed", items: [], title: "",
          employer: "", institution: "", name: "", stack: [], link: "", note: "", start: "", end: "",
        };
        facts.push(owner ? { ...empty, kind: "bullet", parent: owner.key, label: "" } : empty);
        newVersion(s, facts, `Added from question: ${question.question}`, [`New: ${text}`]);
        s.data.question_board.answered[key] = { question: question.question, thin: false };
      }
      dropQuestion(s, questionId);
      return { new_fact_key: key };
    }),
};
