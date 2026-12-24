import { useEffect, useState } from "react";

export type JobTab = "tailor" | "write" | "track";

const TABS: { id: JobTab; label: string }[] = [
  { id: "tailor", label: "Tailor" },
  { id: "write", label: "Write" },
  { id: "track", label: "Track" },
];

const storageKey = (jobId: number) => `offerloop.jobtab.${jobId}`;

/** The open tab for a job, remembered per job. Keys 1, 2 and 3 switch (unless you're typing in a box). */
export function useJobTab(jobId: number): [JobTab, (tab: JobTab) => void] {
  const read = (): JobTab => {
    const saved = localStorage.getItem(storageKey(jobId));
    return saved === "write" || saved === "track" ? saved : "tailor";
  };
  const [tab, setTabState] = useState<JobTab>(read);
  // Opening another job brings back that job's tab.
  useEffect(() => setTabState(read()), [jobId]); // eslint-disable-line react-hooks/exhaustive-deps

  const setTab = (next: JobTab) => {
    setTabState(next);
    localStorage.setItem(storageKey(jobId), next);
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.ctrlKey || event.altKey || event.metaKey || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      const index = ["1", "2", "3"].indexOf(event.key);
      if (index >= 0) setTab(TABS[index]!.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return [tab, setTab];
}

/** Tailor / Write / Track. `counts` puts a small number on a tab (people and notes on Track). */
export function JobTabs({ tab, onChange, counts }: { tab: JobTab; onChange: (tab: JobTab) => void; counts: Partial<Record<JobTab, number>> }) {
  return (
    <div className="job-tabs" role="tablist" aria-label="Job sections">
      {TABS.map((item, index) => (
        <button
          key={item.id}
          role="tab"
          id={`tab-${item.id}`}
          aria-selected={tab === item.id}
          aria-controls={`panel-${item.id}`}
          className={`job-tab ${tab === item.id ? "active" : ""}`}
          title={`${item.label} (${index + 1})`}
          onClick={() => onChange(item.id)}
        >
          {item.label}
          {(counts[item.id] ?? 0) > 0 && <span className="job-tab-count num">{counts[item.id]}</span>}
        </button>
      ))}
    </div>
  );
}
