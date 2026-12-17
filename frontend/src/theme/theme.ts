/**
 * Dark or light. Dark is the default. The choice is saved in Settings (the
 * database) and copied to localStorage, so index.html can paint the right
 * background on the very first frame, before React loads.
 */

import { api } from "../api/client";

export type Theme = "dark" | "light";

const KEY = "offerloop.theme";

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

/** Fired after the theme changes, so every switch (top bar, Settings) shows the same state. */
export const THEME_EVENT = "offerloop:theme";

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // Private mode or storage full: the theme still applies for this visit.
  }
  window.dispatchEvent(new Event(THEME_EVENT));
}

/** Switch now and save it with the other settings, so it's the same after a restart. */
export function chooseTheme(theme: Theme): void {
  applyTheme(theme);
  api.getSettings().then((s) => api.saveSettings({ ...s, theme })).catch(() => undefined);
}

/**
 * Tell other parts of the screen that jobs changed (a status, a PDF, a new
 * job), so the top bar's weekly count and usage refresh without a reload.
 */
export const CHANGED_EVENT = "offerloop:changed";
export function announceChange(): void {
  window.dispatchEvent(new Event(CHANGED_EVENT));
}
