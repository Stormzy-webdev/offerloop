import { describe, expect, it } from "vitest";
import { answerHint, DEFAULT_HINT } from "./answerHints";

describe("answerHint", () => {
  it("gives each seeded question its own example", () => {
    expect(answerHint("Notice period")).toBe("e.g. One month's notice");
    expect(answerHint("Salary expectation")).toContain("R35 000");
  });
  it("falls back to the general hint for your own questions", () => {
    expect(answerHint("Do you have a driver's licence?")).toBe(DEFAULT_HINT);
  });
});
