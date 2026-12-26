import { useEffect, useState } from "react";
import { api, type BackupInfo, type BackupRow, type ClaudeStatus, type ModelChoice, type Settings as SettingsData, type Usage } from "../api/client";
import { DEMO } from "../api/demoMode";
import { chooseTheme, currentTheme, THEME_EVENT, type Theme } from "../theme/theme";
import "./Settings.css";

/**
 * Settings: theme and weekly goal; Claude model, daily call limit and today's
 * usage; Start with Windows, the daily reminder, backups, export and Quit.
 */

const MODELS: { value: ModelChoice; label: string; hint: string }[] = [
  { value: "sonnet", label: "Sonnet", hint: "Careful tailoring, good value on Pro limits." },
  { value: "haiku", label: "Haiku", hint: "Lightest on limits; rewords more loosely." },
  { value: "opus", label: "Opus", hint: "Most capable; uses Pro limits much faster." },
];

export function Settings() {
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [saved, setSaved] = useState<string>("");
  const [usage, setUsage] = useState<Usage | null>(null);
  const [claude, setClaude] = useState<ClaudeStatus | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [canQuit, setCanQuit] = useState(false);
  const [stopped, setStopped] = useState(false);
  const [computerMessage, setComputerMessage] = useState<string | null>(null);
  const [backups, setBackups] = useState<BackupInfo | null>(null);
  const [restoreList, setRestoreList] = useState<BackupRow[] | null>(null); // null while the list is closed
  const [confirmRestore, setConfirmRestore] = useState<string | null>(null);
  const [theme, setTheme] = useState<Theme>(currentTheme());
  const [reminder, setReminder] = useState<boolean | null>(null); // null while Windows is asked or changed
  // Follow the top bar's switch too.
  useEffect(() => {
    const sync = () => setTheme(currentTheme());
    window.addEventListener(THEME_EVENT, sync);
    return () => window.removeEventListener(THEME_EVENT, sync);
  }, []);

  useEffect(() => {
    Promise.all([api.getSettings(), api.getUsage()])
      .then(([s, u]) => {
        setSettings(s);
        setSaved(JSON.stringify(s));
        setUsage(u);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
    // Separate, because checking the login takes a moment.
    api.heartbeat().then((s) => setCanQuit(s.can_quit)).catch(() => undefined);
    api.getBackups().then(setBackups).catch(() => undefined);
    api.getReminder().then((r) => setReminder(r.on)).catch(() => setComputerMessage("Couldn't check the daily reminder."));
    api.getClaudeStatus().then(setClaude).catch(() => setClaude({ ok: false, message: "Couldn't check Claude." }));
  }, []);

  if (stopped)
    return (
      <div className="settings">
        <h1>Offerloop has stopped</h1>
        <p className="muted">You can close this window. Double-click the desktop icon to start it again.</p>
      </div>
    );
  if (error) return <p role="alert">Couldn't load settings: {error}</p>;
  if (!settings || !usage) return <p className="muted">Loading settings…</p>;

  const dirty = JSON.stringify(settings) !== saved;

  async function save() {
    if (!settings) return;
    try {
      // The theme is switched (and saved) at once, maybe from the top bar after
      // this page loaded, so send the one on screen rather than a stale copy.
      const result = await api.saveSettings({ ...settings, theme: currentTheme() });
      setSettings(result);
      setSaved(JSON.stringify(result));
      setUsage(await api.getUsage());
      setMessage("Settings saved.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
  }

  /** Applies at once (it makes or removes a real shortcut), keeping other unsaved edits. */
  async function setStartWithWindows(on: boolean) {
    const base: SettingsData = { ...(JSON.parse(saved) as SettingsData), start_with_windows: on, theme: currentTheme() };
    try {
      const result = await api.saveSettings(base);
      setSettings((current) => (current ? { ...current, start_with_windows: result.start_with_windows } : result));
      setSaved(JSON.stringify(result));
      setComputerMessage(on ? "Offerloop will open when you sign in to Windows." : "Offerloop won't start with Windows.");
    } catch (e) {
      setComputerMessage(e instanceof Error ? e.message : String(e));
    }
  }

  /** Applies at once: it adds or removes a Windows scheduled task. */
  async function setDailyReminder(on: boolean) {
    setReminder(null);
    try {
      setReminder((await api.setReminder(on)).on);
      setComputerMessage(on ? "Daily reminder is on." : "Daily reminder is off.");
    } catch (e) {
      setComputerMessage(e instanceof Error ? e.message : String(e));
      // It may have half worked, so ask Windows instead of guessing.
      api.getReminder().then((r) => setReminder(r.on)).catch(() => setReminder(!on));
    }
  }

  async function backUpNow() {
    try {
      setBackups(await api.backUpNow());
      setComputerMessage("Backup made.");
    } catch (e) {
      setComputerMessage(e instanceof Error ? e.message : String(e));
    }
  }

  async function openRestoreList() {
    setRestoreList(null);
    try {
      setRestoreList(await api.listBackups());
    } catch (e) {
      setComputerMessage(e instanceof Error ? e.message : String(e));
    }
  }

  async function restoreNow(name: string) {
    try {
      const { safety_copy } = await api.restoreBackup(name);
      setConfirmRestore(null);
      setComputerMessage(`Restored. What you had before is kept as ${safety_copy}. Reloading…`);
      // Everything on screen is old now, so start again from a clean page.
      window.setTimeout(() => window.location.assign("/"), 1500);
    } catch (e) {
      setConfirmRestore(null);
      setComputerMessage(e instanceof Error ? e.message : String(e));
    }
  }

  async function quit() {
    try {
      await api.quitApp();
      setStopped(true);
    } catch (e) {
      setComputerMessage(e instanceof Error ? e.message : String(e));
    }
  }

  const resetTime = new Date(usage.resets_at).toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" });
  const modelHint = MODELS.find((m) => m.value === settings.model)?.hint;

  return (
    <div className="settings">
      <h1>Settings</h1>

      <section className="settings-card" aria-labelledby="look-heading">
        <h2 id="look-heading">Appearance and goals</h2>
        <div className="setting-row">
          <div className="setting-label">
            <span id="theme-label">Theme</span>
          </div>
          <div className="segmented" role="radiogroup" aria-labelledby="theme-label">
            {(["dark", "light"] as const).map((value) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={theme === value}
                className={theme === value ? "on" : ""}
                onClick={() => { chooseTheme(value); setTheme(value); }}
              >
                {value === "dark" ? "Dark" : "Light"}
              </button>
            ))}
          </div>
        </div>
        <label className="setting-row">
          <span className="setting-label">
            Weekly goal, applications
          </span>
          <span className="with-unit">
            <input
              type="number"
              min={1}
              max={100}
              value={settings.weekly_goal_applications}
              onChange={(e) => setSettings({ ...settings, weekly_goal_applications: Number(e.target.value) })}
            />
            per week
          </span>
        </label>
        <label className="setting-row">
          <span className="setting-label">
            Weekly goal, messages
            <span className="muted small">0 hides it.</span>
          </span>
          <span className="with-unit">
            <input
              type="number"
              min={0}
              max={100}
              value={settings.weekly_goal_messages}
              onChange={(e) => setSettings({ ...settings, weekly_goal_messages: Number(e.target.value) })}
            />
            per week
          </span>
        </label>
      </section>

      <section className="settings-card" aria-labelledby="claude-heading">
        <h2 id="claude-heading">Claude</h2>
        <p role="status" className={claude === null ? "muted" : claude.ok ? "status-ok" : "status-problem"}>
          {claude === null ? "Checking Claude Code…" : claude.message}
        </p>
        <p className="usage">
          <strong className="num">{usage.used_today}</strong> of {usage.limit} calls used today
          <span className="muted"> · resets {resetTime}</span>
        </p>
        <div className="setting-row">
          <div className="setting-label">
            <span id="model-label">Model</span>
            <span className="muted small">{modelHint}</span>
          </div>
          <div className="segmented" role="radiogroup" aria-labelledby="model-label">
            {MODELS.map((m) => (
              <button
                key={m.value}
                type="button"
                role="radio"
                aria-checked={settings.model === m.value}
                className={settings.model === m.value ? "on" : ""}
                onClick={() => setSettings({ ...settings, model: m.value })}
              >
                {m.label}
                {m.value === "sonnet" && <span className="muted"> · recommended</span>}
              </button>
            ))}
          </div>
        </div>
        <label className="setting-row">
          <span className="setting-label">
            Daily limit
            <span className="muted small">A retry counts as a call.</span>
          </span>
          <span className="with-unit">
            <input
              type="number"
              min={1}
              max={200}
              value={settings.daily_limit}
              onChange={(e) => setSettings({ ...settings, daily_limit: Number(e.target.value) })}
            />
            calls a day
          </span>
        </label>
      </section>

      {/* Start with Windows, the reminder, backups, export and Quit need the real app. */}
      {!DEMO && (
      <section className="settings-card" aria-labelledby="computer-heading">
        <h2 id="computer-heading">This computer</h2>
        <label className="setting-row check-row">
          <span className="setting-label">
            Start with Windows
          </span>
          <input type="checkbox" checked={settings.start_with_windows} onChange={(e) => void setStartWithWindows(e.target.checked)} />
        </label>
        <label className="setting-row check-row">
          <span className="setting-label">
            Daily reminder
            <span className="muted small">A Windows notification at 09:00 when something is due.</span>
          </span>
          <input type="checkbox" checked={reminder === true} disabled={reminder === null} onChange={(e) => void setDailyReminder(e.target.checked)} />
        </label>
        <div className="setting-row">
          <span className="setting-label">
            Backups
            <span className="muted small">
              {backups?.latest_at
                ? `Last backup ${new Date(backups.latest_at).toLocaleString("en-ZA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}. `
                : "No backup yet. "}
              Daily, the last 14 are kept.
            </span>
          </span>
          <span className="button-row">
            <button onClick={() => void openRestoreList()}>Restore…</button>
            <button onClick={() => void backUpNow()}>Back up now</button>
          </span>
        </div>
        {restoreList && (
          <div className="restore-list" role="region" aria-label="Restore from a backup">
            {restoreList.length === 0 ? (
              <p className="muted small">No backups yet.</p>
            ) : (
              <ul>
                {restoreList.map((b) => (
                  <li key={b.name}>
                    <span>
                      {new Date(b.made_at).toLocaleString("en-ZA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                      <span className="muted small"> · {b.jobs === null ? "can't be read" : `${b.jobs} ${b.jobs === 1 ? "job" : "jobs"}`} · {b.size_kb} KB</span>
                      {b.name.startsWith("before-restore-") && <span className="muted small"> · kept before a restore</span>}
                    </span>
                    {confirmRestore === b.name ? (
                      <span className="restore-confirm">
                        <span className="small">
                          This replaces everything in Offerloop with the copy from{" "}
                          {new Date(b.made_at).toLocaleDateString("en-ZA", { day: "numeric", month: "short" })}. A copy of what you have now is kept first.
                        </span>
                        <button onClick={() => setConfirmRestore(null)}>Cancel</button>
                        <button className="primary" onClick={() => void restoreNow(b.name)}>Restore</button>
                      </span>
                    ) : (
                      <button disabled={b.jobs === null} onClick={() => setConfirmRestore(b.name)}>Restore</button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="setting-row">
          <span className="setting-label">
            Export
            <span className="muted small">Every job as a CSV for Excel or Google Sheets.</span>
          </span>
          <a className="button-link" href={api.applicationsCsvUrl} download>
            Export to spreadsheet
          </a>
        </div>
        <div className="setting-row">
          <span className="setting-label">
            Quit
            <span className="muted small">
              {canQuit
                ? "It also stops by itself a few minutes after you close the window."
                : "Developer mode: Ctrl+C in the terminal."}
            </span>
          </span>
          <button onClick={() => void quit()} disabled={!canQuit}>
            Quit Offerloop
          </button>
        </div>
        {computerMessage && <p role="status">{computerMessage}</p>}
      </section>
      )}

      {(dirty || message) && (
        <div className="save-bar" role="region" aria-label="Save settings">
          <span role="status">{dirty ? "You have unsaved changes." : message}</span>
          {dirty && (
            <>
              <button onClick={() => setSettings(JSON.parse(saved) as SettingsData)}>Discard</button>
              <button className="primary" onClick={save}>
                Save settings
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
