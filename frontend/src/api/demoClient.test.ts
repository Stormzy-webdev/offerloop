/** The hosted demo's client: it reads the committed data pack and keeps changes in memory. */
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, resetDemo } from "./demoClient";
import { DEMO_MESSAGE } from "./demoMode";

const raw = readFileSync(new URL("../../public/demo/data.json", import.meta.url), "utf8");
/** Job 28 is the invented job still waiting for review, with one blocked line. */
const JOB = 28;

beforeEach(() => {
  // 30 days after the pack was made (its anchor is a Thursday), so there are whole weeks to shift.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2027-01-23T12:00:00"));
  vi.stubGlobal("fetch", vi.fn(async () => new Response(raw)));
  resetDemo();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const view = () => api.getJob(JOB);
const tailored = async () => (await view()).tailored!;

describe("loading", () => {
  it("fetches only the bundled file, once", async () => {
    await api.listJobs();
    await api.getSummary();
    expect(vi.mocked(fetch).mock.calls.map((call) => String(call[0]))).toEqual(["/demo/data.json"]);
  });

  it("moves dates by whole weeks, never into the future", async () => {
    const summary = await api.getSummary();
    const { job } = await view();
    expect(job.created_at.slice(0, 10)).toBe("2027-01-18"); // 21 December + 4 weeks
    expect(new Date(`${summary.week_start}T12:00:00`).getDay()).toBe(1); // still a Monday
    expect((await view()).freshness.days_ago).toBeGreaterThanOrEqual(0);
  });

  it("hands out copies, so a screen can't change the store", async () => {
    (await view()).job.company = "Changed";
    expect((await view()).job.company).toBe("Foxglove Health");
  });
});

describe("status moves", () => {
  it("makes a PDF, marks the job applied, counts it, and undoes it", async () => {
    const before = await api.getSummary();
    const made = await api.makePdf(JOB);
    expect(api.exportUrl(made.file)).toBe(`/demo/pdf/${made.file}`);

    await api.markApplied(JOB);
    expect((await view()).job.status).toBe("applied");
    expect((await api.getSummary()).applied_this_week).toBe(before.applied_this_week + 1);

    await api.setStatus(JOB, "interview");
    expect((await api.listJobs()).find((item) => item.job.id === JOB)?.job.status).toBe("interview");
    expect((await api.getEvents(JOB)).at(-1)?.data).toEqual({ from: "applied", to: "interview" });
    await expect(api.setStatus(JOB, "saved")).rejects.toThrow("already applied");

    await api.setStatus(JOB, "applied");
    await api.undoApplied(JOB);
    expect((await view()).job.status).toBe("saved");
  });

  it("forgets everything on reload", async () => {
    await api.setStatus(JOB, "skipped");
    resetDemo();
    expect((await view()).job.status).toBe("saved");
  });
});

describe("the tailored CV", () => {
  it("accepts a line", async () => {
    const cv = await tailored();
    const line = cv.lines.find((l) => l.state === "proposed" && l.check.ok)!;
    const after = await api.lineAction(cv.id, line.id, "accept");
    expect(after.lines.find((l) => l.id === line.id)?.state).toBe("accepted");
    expect((await tailored()).lines.find((l) => l.id === line.id)?.state).toBe("accepted");
  });

  it("keeps a blocked line blocked until you override it", async () => {
    const cv = await tailored();
    const blocked = cv.lines.find((l) => !l.check.ok)!;
    await expect(api.lineAction(cv.id, blocked.id, "accept")).rejects.toThrow("blocked");

    const edited = await api.lineAction(cv.id, blocked.id, "edit", "Something new and unchecked");
    expect(edited.lines.find((l) => l.id === blocked.id)?.check.ok).toBe(false);

    await api.lineAction(cv.id, blocked.id, "override");
    const item = (await view()).checklist.find((c) => c.id === "blocked_lines");
    expect(item?.passed).toBe(true);
  });

  it("leaves a rejected line alone when its proposal is blocked", async () => {
    const cv = await tailored();
    const blocked = cv.lines.find((line) => !line.check.ok)!;
    await api.lineAction(cv.id, blocked.id, "reject");
    await expect(api.lineAction(cv.id, blocked.id, "accept")).rejects.toThrow("blocked");
    const after = (await tailored()).lines.find((line) => line.id === blocked.id)!;
    expect(after).toMatchObject({ state: "rejected", text: blocked.original_text, check: { ok: true } });
  });

  it("never says new wording passed the fact check", async () => {
    const cv = await tailored();
    const line = cv.lines.find((l) => l.check.ok)!;
    const after = await api.lineAction(cv.id, line.id, "edit", "My own words");
    expect(after.lines.find((l) => l.id === line.id)?.check.flags).toEqual(["Not checked in the demo"]);
    const back = await api.lineAction(cv.id, line.id, "reject");
    expect(back.lines.find((l) => l.id === line.id)?.text).toBe(line.original_text);
  });

  it("accepts all but the blocked line, adds a bullet back and removes it", async () => {
    const cv = await tailored();
    const { left_blocked, tailored: after } = await api.acceptAll(cv.id);
    expect(left_blocked).toBe(1);
    expect(after.lines.filter((l) => l.state === "proposed")).toHaveLength(1);

    const spare = (await view()).left_out[0]!;
    const added = (await api.addLine(cv.id, spare.key)).lines.find((l) => l.change_type === "added")!;
    expect((await view()).left_out.map((l) => l.key)).not.toContain(spare.key);
    await api.removeLine(cv.id, added.id);
    expect((await view()).left_out.map((l) => l.key)).toContain(spare.key);
  });
});

describe("other writes", () => {
  it("adds, saves and deletes an answer", async () => {
    const added = await api.addAnswer("Why this company?");
    await api.saveAnswer(added.id, "Because of the product.");
    expect((await api.getAnswers()).at(-1)).toMatchObject({ question: "Why this company?", answer: "Because of the product." });
    await api.deleteAnswer(added.id);
    expect((await api.getAnswers()).map((a) => a.id)).not.toContain(added.id);
  });

  it("saves a pasted advert without analysing it", async () => {
    const text = "Junior Developer at Lantern Logistics\nWe need someone who likes small changes.";
    const { job } = await api.createJob(text);
    expect((await api.listJobs()).find((i) => i.job.id === job.id)?.title_guess).toBe("Junior Developer at Lantern Logistics");
    expect((await api.getJob(job.id)).analysis).toBeNull();
    expect((await api.createJob(text)).already_saved).toBe(true);
  });

  it("answers a question with a new Master CV fact", async () => {
    const question = (await api.getQuestionBoard()).open[0]!;
    const { new_fact_key } = await api.answerQuestion(question.id, "yes", "Deployed a small API to a cloud host.");
    expect((await api.getFacts()).version?.facts.map((f) => f.key)).toContain(new_fact_key);
    expect((await api.getQuestionBoard()).open.map((q) => q.id)).not.toContain(question.id);
  });

  it("says Claude isn't here", async () => {
    await expect(api.analyse(JOB)).rejects.toThrow(DEMO_MESSAGE);
    await expect(api.review(JOB)).rejects.toThrow(DEMO_MESSAGE);
    await expect(api.polishAnswer(1, "x")).rejects.toThrow(DEMO_MESSAGE);
  });
});
