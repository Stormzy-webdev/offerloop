import { useEffect, useRef, useState } from "react";
import { BrowserRouter, HashRouter, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api, type Summary, type Usage } from "./api/client";
import { DEMO } from "./api/demoMode";
import { AnswerDrawer } from "./components/AnswerDrawer";
import { DemoBanner } from "./components/DemoBanner";
import { ShortcutsHelp } from "./components/ShortcutsHelp";
import { Jobs } from "./screens/Jobs";
import { MasterCV } from "./screens/MasterCV";
import { Pipeline } from "./screens/Pipeline";
import { Settings } from "./screens/Settings";
import { Stats } from "./screens/Stats";
import { applyTheme, CHANGED_EVENT, chooseTheme, currentTheme, THEME_EVENT, type Theme } from "./theme/theme";
import "./App.css";

const HEARTBEAT_MS = 30_000;

// The demo is plain files on a host that knows nothing about our pages, so its addresses go
// after a # (…/offerloop/#/jobs/3). Then a reload or a shared link still finds index.html.
const Router = DEMO ? HashRouter : BrowserRouter;

/**
 * Tell the backend this window is still open. When the window closes the
 * beats stop, and the launched backend shuts itself down a few minutes later.
 */
function useHeartbeat() {
  useEffect(() => {
    const beat = () => void api.heartbeat().catch(() => undefined); // a missed beat is harmless
    beat();
    const timer = window.setInterval(beat, HEARTBEAT_MS);
    // Browsers slow timers in hidden windows, so also beat when it's shown again.
    const onVisible = () => document.visibilityState === "visible" && beat();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);
}

/** The saved theme wins over whatever index.html guessed from localStorage. */
function useSavedTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(currentTheme());
  useEffect(() => {
    const sync = () => setTheme(currentTheme());
    window.addEventListener(THEME_EVENT, sync);
    api.getSettings().then((s) => applyTheme(s.theme)).catch(() => undefined);
    return () => window.removeEventListener(THEME_EVENT, sync);
  }, []);
  return [theme, chooseTheme];
}

/** App shell: the top bar and the current screen. */
export function App() {
  useHeartbeat();
  const [theme, setTheme] = useSavedTheme();
  return (
    <Router>
      {DEMO && <DemoBanner />}
      <TopBar theme={theme} onTheme={setTheme} />
      <Screen />
    </Router>
  );
}

function TopBar({ theme, onTheme }: { theme: Theme; onTheme: (theme: Theme) => void }) {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [answersOpen, setAnswersOpen] = useState(false);
  const [keysOpen, setKeysOpen] = useState(false);
  // A job's page belongs under "Jobs". From the router, so it works with # addresses too.
  const onJob = useLocation().pathname.startsWith("/jobs/");

  // "?" opens the shortcuts list, unless you're typing in a box.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.key === "?" && !["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) setKeysOpen((open) => !open);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    const load = () => {
      api.getSummary().then(setSummary).catch(() => undefined);
      api.getUsage().then(setUsage).catch(() => undefined);
    };
    load();
    window.addEventListener(CHANGED_EVENT, load);
    const timer = window.setInterval(load, 60_000);
    return () => {
      window.removeEventListener(CHANGED_EVENT, load);
      window.clearInterval(timer);
    };
  }, []);

  return (
    <>
    <header className="topbar">
      <span className="brand">
        <BrandMark />
        Offerloop
      </span>
      <nav aria-label="Main">
        <NavLink to="/" end className={({ isActive }) => (isActive || onJob ? "active" : "")}>
          Jobs
        </NavLink>
        <NavLink to="/pipeline">Pipeline</NavLink>
        <NavLink to="/stats">Stats</NavLink>
        <NavLink to="/cv">Master CV</NavLink>
        <NavLink to="/settings">Settings</NavLink>
      </nav>
      <div className="topbar-end">
        <StatusGroup summary={summary} usage={usage} />
        <button className="icon-button" onClick={() => setAnswersOpen(true)} aria-label="Answers" title="Answers: your saved replies to common application questions">
          <AnswersIcon />
        </button>
        <button
          className="icon-button"
          onClick={() => onTheme(theme === "dark" ? "light" : "dark")}
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          title={theme === "dark" ? "Light mode" : "Dark mode"}
        >
          {theme === "dark" ? <SunIcon /> : <MoonIcon />}
        </button>
      </div>
    </header>
    {answersOpen && <AnswerDrawer onClose={() => setAnswersOpen(false)} />}
    {keysOpen && <ShortcutsHelp onClose={() => setKeysOpen(false)} />}
    </>
  );
}

/**
 * One compact button with this week's applications and today's Claude calls. It opens a small
 * panel with the detail: the week, messages (only if you set a goal) and the daily call limit.
 */
function StatusGroup({ summary, usage }: { summary: Summary | null; usage: Usage | null }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  if (!summary && !usage) return null;

  const goal = summary?.weekly_goal ?? 0;
  const done = summary?.applied_this_week ?? 0;
  return (
    <div className="status-group" ref={box}>
      <button className="quiet status-button" onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="dialog" title="This week and today's Claude calls">
        {goal > 0 && (
          <span className="topbar-stat">
            <span className="num strong">{done} / {goal}</span> <span className="topbar-word">this week</span>
            <span className="topbar-bar" aria-hidden="true">
              <span style={{ width: `${Math.min(done / goal, 1) * 100}%` }} className={done >= goal ? "met" : ""} />
            </span>
          </span>
        )}
        {usage && (
          <span className="topbar-stat">
            <span className="num strong">{usage.used_today} / {usage.limit}</span> <span className="topbar-word">Claude</span>
          </span>
        )}
        <span aria-hidden="true" className="status-caret">▾</span>
      </button>
      {open && (
        <dl className="status-panel">
          {goal > 0 && (
            <div>
              <dt>Applications this week</dt>
              <dd><span className="num strong">{done} / {goal}</span> marked applied since Monday</dd>
            </div>
          )}
          {summary && summary.message_goal > 0 && (
            <div>
              <dt>Messages this week</dt>
              <dd><span className="num strong">{summary.messages_this_week} / {summary.message_goal}</span> logged with Message sent</dd>
            </div>
          )}
          {usage && (
            <div>
              <dt>Claude calls today</dt>
              <dd><span className="num strong">{usage.used_today} / {usage.limit}</span> used, resets at midnight</dd>
            </div>
          )}
        </dl>
      )}
    </div>
  );
}

/** The app icon, drawn small: a loop that isn't quite closed, finished by a dot. */
function BrandMark() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <rect width="24" height="24" rx="6" fill="var(--accent-strong)" />
      <path d="M17 7.5A6 6 0 1 0 18 12" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" />
      <circle cx="17.6" cy="7.2" r="1.9" fill="#fff" />
    </svg>
  );
}

function AnswersIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.4A8 8 0 1 1 21 12z" />
    </svg>
  );
}

function SunIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  );
}

/** The Jobs screen uses the full width and height; the others are a readable column. */
function Screen() {
  const { pathname } = useLocation();
  const full = pathname === "/" || pathname.startsWith("/jobs/") || pathname === "/pipeline";
  return (
    <main className={full ? "screen-full" : "screen"}>
      <Routes>
        <Route path="/" element={<Jobs />} />
        <Route path="/jobs/:id" element={<Jobs />} />
        <Route path="/pipeline" element={<Pipeline />} />
        <Route path="/stats" element={<Stats />} />
        <Route path="/cv" element={<MasterCV />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </main>
  );
}

function NotFound() {
  return (
    <section>
      <h1>Not found</h1>
      <p className="muted">There's nothing at this address.</p>
    </section>
  );
}
