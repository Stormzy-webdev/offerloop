/**
 * True only in the hosted demo build (`npm run build:demo`): invented data, nothing saved.
 * vite.config.ts sets VITE_DEMO, so the demo-only parts of the screens are dropped from the normal build.
 */
export const DEMO = import.meta.env.VITE_DEMO === "1";

/** What the demo says when something would need Claude. */
export const DEMO_MESSAGE = "This demo has saved results only. The real app does this with Claude.";

export const REPO_URL = "https://github.com/Stormzy-webdev/offerloop";
