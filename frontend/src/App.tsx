import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { MasterCV } from "./screens/MasterCV";
import "./App.css";

/** App shell: a slim top bar and the current screen. */
export function App() {
  return (
    <BrowserRouter>
      <header className="topbar">
        <span className="brand">Offerloop</span>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Jobs
          </NavLink>
          <NavLink to="/cv">Master CV</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
      </header>
      <main className="screen">
        <Routes>
          <Route path="/" element={<Placeholder title="Jobs" text="The job list arrives in step 1e." />} />
          <Route path="/cv" element={<MasterCV />} />
          <Route path="/settings" element={<Placeholder title="Settings" text="Settings arrive in step 1c." />} />
          <Route path="*" element={<Placeholder title="Not found" text="There's nothing at this address." />} />
        </Routes>
      </main>
    </BrowserRouter>
  );
}

function Placeholder({ title, text }: { title: string; text: string }) {
  return (
    <section>
      <h1>{title}</h1>
      <p className="muted">{text}</p>
    </section>
  );
}
