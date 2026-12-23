import { describe, expect, it } from "vitest";
import { interviewNote, replyNote } from "./statsNotes";

describe("stats notes", () => {
  it("shows counts, not percentages, before there are enough outcomes", () => {
    const early = { replies: 2, interviews: 1, known_outcomes: 2, outcomes_needed: 3, reply_rate: 1, interview_rate: 0.5 };
    expect(replyNote(early)).toEqual({ text: "2 of 2 so far", muted: true });
    expect(interviewNote(early)).toEqual({ text: "1 of 2 replies so far", muted: true });
  });
  it("shows percentages once there are enough", () => {
    const enough = { replies: 3, interviews: 1, known_outcomes: 10, outcomes_needed: 0, reply_rate: 0.3, interview_rate: 1 / 3 };
    expect(replyNote(enough)).toEqual({ text: "30% of 10 known outcomes", muted: false });
    expect(interviewNote(enough)?.text).toBe("33% of 3 replies");
  });
  it("has no interview note without replies", () => {
    expect(interviewNote({ replies: 0, interviews: 0, outcomes_needed: 0, interview_rate: null })).toBeUndefined();
  });
});
