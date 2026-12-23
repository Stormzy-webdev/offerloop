// The small notes under the Replies and Interviews figures on the Stats screen.
// Until there are enough known outcomes a percentage would look more certain than
// it is, so we show the plain counts in muted text instead.

const percent = (rate: number | null) => (rate === null ? "n/a" : `${Math.round(rate * 100)}%`);

export interface Note { text: string; muted: boolean }

export function replyNote(s: { replies: number; known_outcomes: number; outcomes_needed: number; reply_rate: number | null }): Note {
  if (s.outcomes_needed > 0) return { text: `${s.replies} of ${s.known_outcomes} so far`, muted: true };
  return { text: `${percent(s.reply_rate)} of ${s.known_outcomes} known outcomes`, muted: false };
}

export function interviewNote(s: { replies: number; interviews: number; outcomes_needed: number; interview_rate: number | null }): Note | undefined {
  if (s.replies === 0) return undefined;
  if (s.outcomes_needed > 0) return { text: `${s.interviews} of ${s.replies} replies so far`, muted: true };
  return { text: `${percent(s.interview_rate)} of ${s.replies} replies`, muted: false };
}

/** 160 seconds as "2m 40s"; under a minute as "45s". */
export function minutesAndSeconds(total: number): string {
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return minutes === 0 ? `${seconds}s` : `${minutes}m ${String(seconds).padStart(2, "0")}s`;
}
