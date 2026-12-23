import { describe, expect, it } from "vitest";
import { showDateChips } from "./dateChips";

describe("showDateChips", () => {
  it("shows them only while a job is still to do", () => {
    expect(showDateChips("saved")).toBe(true);
  });
  it("hides them once skipped, applied, finished or expired", () => {
    for (const status of ["skipped", "applied", "replied", "interview", "offer", "rejected", "no_reply", "withdrawn", "expired"] as const) {
      expect(showDateChips(status)).toBe(false);
    }
  });
});
