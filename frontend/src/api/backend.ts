/**
 * The real implementation: every call the app makes to the FastAPI backend.
 * Screens don't import this file; they import `api` from ./client.
 */

import {
  ApiError,
  type Analysis,
  type BackupInfo,
  type BackupRow,
  type BankAnswer,
  type ClaudeStatus,
  type Contact,
  type Duplicate,
  type EditableJobField,
  type Export,
  type Fact,
  type FactVersion,
  type FactVersionSummary,
  type GapCount,
  type Health,
  type Job,
  type JobEvent,
  type JobListItem,
  type JobStatus,
  type JobView,
  type LineAction,
  type People,
  type Person,
  type PersonInput,
  type Polished,
  type QuestionBoard,
  type QueueItem,
  type Reminder,
  type Review,
  type Settings,
  type Stats,
  type Summary,
  type SystemStatus,
  type TailoredCV,
  type Usage,
} from "./client";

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
  getReminder: () => request<Reminder>("/system/reminder"),
  setReminder: (on: boolean) => request<Reminder>("/system/reminder", { method: "PUT", ...json({ on }) }),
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

/** The shape of the client. The demo client is type-checked against it, so it can't fall behind. */
export type Api = typeof api;
