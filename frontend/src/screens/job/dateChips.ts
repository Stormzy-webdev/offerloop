import type { JobStatus } from "../../api/client";

/**
 * Posting-age and closing-date chips only help while you're still deciding. Once a job is
 * applied for, expired or finished, "posting date unknown" or "Closes in 3 days" is noise.
 */
export function showDateChips(status: JobStatus): boolean {
  return status === "saved" || status === "skipped";
}
