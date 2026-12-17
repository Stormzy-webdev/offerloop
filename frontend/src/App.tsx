import { useEffect } from "react";
import { BrowserRouter, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api/client";
import { Jobs } from "./screens/Jobs";
import { MasterCV } from "./screens/MasterCV";
import { Settings } from "./screens/Settings";
import "./App.css";

const HEARTBEAT_MS = 30_000;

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

/** App shell: a slim top bar and the current screen. */
export function App() {
  useHeartbeat();
  return (
    <BrowserRouter>
      <header className="topbar">
        <span className="brand">Offerloop</span>
        <nav aria-label="Main">
          <NavLink to="/" end className={({ isActive }) => (isActive || isJobPath() ? "active" : "")}>
            Jobs
          </NavLink>
          <NavLink to="/cv">Master CV</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
      </header>
      <Screen />
    </BrowserRouter>
  );
}

function isJobPath(): boolean {
  return window.location.pathname.startsWith("/jobs/");
}

/** The Jobs screen uses the full width and height; the others are a readable column. */
function Screen() {
  const { pathname } = useLocation();
  const full = pathname === "/" || pathname.startsWith("/jobs/");
  return (
    <main className={full ? "screen-full" : "screen"}>
      <Routes>
        <Route path="/" element={<Jobs />} />
        <Route path="/jobs/:id" element={<Jobs />} />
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
