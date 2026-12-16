import { BrowserRouter, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { Jobs } from "./screens/Jobs";
import { MasterCV } from "./screens/MasterCV";
import { Settings } from "./screens/Settings";
import "./App.css";

/** App shell: a slim top bar and the current screen. */
export function App() {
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
