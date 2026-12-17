import { describe, expect, it } from "vitest";
import { followUpMessage } from "./followUp";

describe("followUpMessage", () => {
  it("greets the contact by first name and names the role, company and date", () => {
    const text = followUpMessage({
      title: "Junior Developer", company: "Fictional Co", contact_person: "Lindiwe Dube, Talent Partner", applied_at: "2026-12-08T10:00:00+00:00",
    });
    expect(text.startsWith("Hi Lindiwe,")).toBe(true);
    expect(text).toContain("the Junior Developer role at Fictional Co on 8 December");
  });

  it("falls back to plain wording when the job has no details", () => {
    const text = followUpMessage({ title: null, company: null, applied_at: null });
    expect(text.startsWith("Hi there,")).toBe(true);
    expect(text).toContain("I applied for the role and wanted to check in");
  });
});
