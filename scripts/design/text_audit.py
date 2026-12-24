"""How much text and how many buttons each screen shows. Run it against the demo server only.

Usage: python scripts/design/text_audit.py <port> [out folder for screenshots]

It counts the words in the main area (including what you'd scroll to) and the visible buttons,
so a "less text" change can show a before and after number instead of a feeling.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = f"http://127.0.0.1:{sys.argv[1]}"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else None
# Demo job ids: 1 analysed, 2 applied with a follow-up due, 4 interview, 6 saved and not analysed.
SCREENS = [("home", "/"), ("job-analysed", "/jobs/1"), ("job-applied", "/jobs/2"), ("job-new", "/jobs/6"),
           ("pipeline", "/pipeline"), ("stats", "/stats"), ("master-cv", "/cv"), ("settings", "/settings")]

MEASURE = """() => {
  const shown = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const main = document.querySelector('main') || document.body;
  return {
    words: (main.innerText || '').split(/\\s+/).filter(Boolean).length,
    buttons: [...main.querySelectorAll('button, a.button-link')].filter(shown).length,
  };
}"""

results = {}
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    for name, path in SCREENS:
        page.goto(BASE + path)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(600)
        results[name] = page.evaluate(MEASURE)
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(OUT / f"{name}.png"))
    browser.close()

print(json.dumps(results, indent=1))
