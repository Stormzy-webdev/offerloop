/**
 * The ONLY module that talks to the backend.
 *
 * Every screen calls these functions instead of using fetch() directly.
 * In Phase 5 the static demo replaces this file's implementation with one
 * that reads bundled demo data, and no screen has to change.
 */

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

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) });

export const api = {
  health: () => request<Health>("/health"),

  getFacts: () => request<{ version: FactVersion | null }>("/cv/facts"),
  saveFacts: (facts: Fact[], note: string) =>
    request<FactVersion>("/cv/facts", { method: "PUT", ...json({ facts, note }) }),
  getFactVersions: () => request<FactVersionSummary[]>("/cv/versions"),
  getContact: () => request<Contact>("/cv/contact"),
  saveContact: (contact: Contact) => request<Contact>("/cv/contact", { method: "PUT", ...json(contact) }),

  getSettings: () => request<Settings>("/settings"),
  saveSettings: (settings: Settings) => request<Settings>("/settings", { method: "PUT", ...json(settings) }),
  getUsage: () => request<Usage>("/usage"),
  getClaudeStatus: () => request<ClaudeStatus>("/claude-status"),
};
