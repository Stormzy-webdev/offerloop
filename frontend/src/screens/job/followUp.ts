/** What a follow-up message needs from a job (a Job and a home-screen FollowUp both have these). */
export interface FollowUpSubject {
  title: string | null;
  company: string | null;
  contact_person?: string | null;
  applied_at: string | null;
}

/**
 * A short, polite check-in to send yourself, a week after applying. Built
 * from the job's own details in code (no Claude call), so nothing in it can
 * be made up. "Lindiwe Dube, Talent Partner" becomes "Hi Lindiwe".
 */
export function followUpMessage(job: FollowUpSubject): string {
  const firstName = job.contact_person?.split(/[,(]/)[0]?.trim().split(/\s+/)[0];
  const role = job.title ? `the ${job.title} role` : "the role";
  const at = job.company ? ` at ${job.company}` : "";
  const when = job.applied_at ? ` on ${new Date(job.applied_at).toLocaleDateString("en-ZA", { day: "numeric", month: "long" })}` : "";
  return [
    `Hi ${firstName || "there"},`,
    "",
    `I applied for ${role}${at}${when} and wanted to check in. I'm still very interested, and I'm happy to send anything else that would help.`,
    "",
    "Thank you for your time.",
    "Kind regards",
  ].join("\n");
}
