import { describe, expect, it } from "vitest";
import { showDateChips } from "./dateChips";

describe("showDateChips", () => {
  it("shows them while a job is still to do or skipped", () => {
    expect(showDateChips("saved")).toBe(true);
    expect(showDateChips("skipped")).toBe(true);
  });
  it("hides them once applied, finished or expired", () => {
    for (const status of ["applied", "replied", "interview", "offer", "rejected", "no_reply", "withdrawn", "expired"] as const) {
      expect(showDateChips(status)).toBe(false);
    }
  });
});
