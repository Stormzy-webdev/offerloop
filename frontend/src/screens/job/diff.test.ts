import { describe, expect, it } from "vitest";
import { changeRatio, wordDiff } from "./diff";

/** Put the diff back together: "same" and "del" give the old text, "same" and "ins" the new. */
const rebuild = (parts: ReturnType<typeof wordDiff>, kinds: string[]) =>
  parts.filter((p) => kinds.includes(p.kind)).map((p) => p.text).join("");

describe("wordDiff", () => {
  it("rebuilds both the old and the new text exactly", () => {
    const before = "Wrote a FastAPI service that replaced a shared spreadsheet.";
    const after = "Built a REST API in FastAPI and PostgreSQL that replaced a shared spreadsheet.";
    const parts = wordDiff(before, after);
    expect(rebuild(parts, ["same", "del"])).toBe(before);
    expect(rebuild(parts, ["same", "ins"])).toBe(after);
  });

  it("marks removed and added words", () => {
    const parts = wordDiff("Led a team of 3 interns", "Led a team of 3 junior developers");
    expect(parts.some((p) => p.kind === "del" && p.text.includes("interns"))).toBe(true);
    expect(parts.some((p) => p.kind === "ins" && p.text.includes("junior developers"))).toBe(true);
  });

  it("returns one unchanged part when the texts are equal", () => {
    expect(wordDiff("Same line", "Same line")).toEqual([{ kind: "same", text: "Same line" }]);
  });

  it("handles an empty side", () => {
    expect(wordDiff("", "New text")).toEqual([{ kind: "ins", text: "New text" }]);
    expect(wordDiff("Old text", "")).toEqual([{ kind: "del", text: "Old text" }]);
  });
});

describe("changeRatio", () => {
  it("is 0 for the same text and for two empty texts", () => {
    expect(changeRatio("Same line here", "Same line here")).toBe(0);
    expect(changeRatio("", "")).toBe(0);
  });

  it("is 1 when nothing is shared", () => {
    expect(changeRatio("one two three", "four five six")).toBe(1);
    expect(changeRatio("", "New text")).toBe(1);
  });

  it("is small for a one-word swap", () => {
    // 1 word removed + 1 added, out of 12 words in both versions.
    expect(changeRatio("Led a team of 3 interns", "Led a team of 3 juniors")).toBeCloseTo(2 / 12);
  });

  it("is high for a heavy rewrite and low for a light one", () => {
    expect(changeRatio("Backend: Python, FastAPI", "Designed dashboards for logistics managers")).toBeGreaterThan(0.4);
    expect(changeRatio("Wrote a REST API in FastAPI", "Wrote a REST API in FastAPI and PostgreSQL")).toBeLessThan(0.4);
  });
});
