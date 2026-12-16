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

export const api = {
  health: () => request<Health>("/health"),
};
