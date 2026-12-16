import { useEffect, useState } from "react";
import { api, type ClaudeStatus, type ModelChoice, type Settings as SettingsData, type Usage } from "../api/client";
import "./Settings.css";

/**
 * Settings, step 1c: Claude model, daily call limit and today's usage.
 * Weekly goals, theme, backup, start with Windows and Quit arrive with the
 * steps that use them.
 */

const MODELS: { value: ModelChoice; label: string; hint: string }[] = [
  { value: "sonnet", label: "Sonnet (recommended)", hint: "Careful tailoring, good value on Pro limits." },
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

  useEffect(() => {
    Promise.all([api.getSettings(), api.getUsage()])
      .then(([s, u]) => {
        setSettings(s);
        setSaved(JSON.stringify(s));
        setUsage(u);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
    // Separate, because checking the login takes a moment.
    api.getClaudeStatus().then(setClaude).catch(() => setClaude({ ok: false, message: "Couldn't check Claude." }));
  }, []);

  if (error) return <p role="alert">Couldn't load settings: {error}</p>;
  if (!settings || !usage) return <p className="muted">Loading settings…</p>;

  const dirty = JSON.stringify(settings) !== saved;

  async function save() {
    if (!settings) return;
    try {
      const result = await api.saveSettings(settings);
      setSettings(result);
      setSaved(JSON.stringify(result));
      setUsage(await api.getUsage());
      setMessage("Settings saved.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
  }

  const resetTime = new Date(usage.resets_at).toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" });

  return (
    <div className="settings">
      <h1>Settings</h1>

      <section className="settings-card" aria-labelledby="claude-heading">
        <h2 id="claude-heading">Claude</h2>
        <p role="status" className={claude === null ? "muted" : claude.ok ? "status-ok" : "status-problem"}>
          {claude === null ? "Checking Claude Code…" : claude.message}
        </p>
        <p className="usage">
          <strong>{usage.used_today}</strong> of {usage.limit} calls used today
          <span className="muted"> · resets {resetTime}</span>
        </p>

        <fieldset>
          <legend>Model</legend>
          {MODELS.map((m) => (
            <label key={m.value} className="radio">
              <input
                type="radio"
                name="model"
                value={m.value}
                checked={settings.model === m.value}
                onChange={() => setSettings({ ...settings, model: m.value })}
              />
              <span>
                {m.label}
                <span className="muted"> · {m.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>

        <label className="narrow">
          Daily limit (Claude calls; a retry counts as a call)
          <input
            type="number"
            min={1}
            max={200}
            value={settings.daily_limit}
            onChange={(e) => setSettings({ ...settings, daily_limit: Number(e.target.value) })}
          />
        </label>
      </section>

      <div className="settings-actions">
        <button className="primary" onClick={save} disabled={!dirty}>
          Save settings
        </button>
        {message && <span role="status">{message}</span>}
      </div>
    </div>
  );
}
