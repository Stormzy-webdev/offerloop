import { describe, expect, it } from "vitest";
import type { CheckItem } from "../../api/client";
import { checklistSummary } from "./BeforeYouSend";

const item = (severity: CheckItem["severity"], passed: boolean): CheckItem => ({
  id: `${severity}-${passed}`, severity, title: "t", detail: "", passed, line_id: null, fix: null,
});

describe("checklistSummary", () => {
  it("leads with what must be fixed", () => {
    expect(checklistSummary([item("fix", false), item("fix", false), item("tip", false)])).toEqual({ text: "2 to fix", tone: "fix" });
  });
  it("falls back to checks, then tips, then all clear", () => {
    expect(checklistSummary([item("fix", true), item("check", false)]).text).toBe("1 to check");
    expect(checklistSummary([item("tip", false), item("tip", false)]).text).toBe("2 tips");
    expect(checklistSummary([item("fix", true), item("tip", true)])).toEqual({ text: "All clear", tone: "clear" });
  });
});
