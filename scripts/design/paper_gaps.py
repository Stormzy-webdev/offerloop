"""D1 check: vertical gaps between consecutive CV lines on the demo job, plus the shots for review.
Usage: python paper_gaps.py <port> [out folder]. Demo server only (fictional data)."""
import json
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = f"http://127.0.0.1:{sys.argv[1]}"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else None


def set_theme(theme: str) -> None:
    settings = json.load(urllib.request.urlopen(f"{BASE}/api/settings"))
    settings["theme"] = theme
    req = urllib.request.Request(f"{BASE}/api/settings", data=json.dumps(settings).encode(), method="PUT",
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req)


GAPS = """() => {
    const lines = [...document.querySelectorAll('.sheet .paper, .sheet .paper-heading')]
        .map(el => el.getBoundingClientRect()).filter(r => r.height > 0);
    const gaps = [];
    for (let i = 1; i < lines.length; i++) gaps.push(Math.round(lines[i].top - lines[i - 1].bottom));
    return {count: lines.length, largest: Math.max(...gaps), gaps: gaps.sort((a, b) => b - a).slice(0, 5),
            primaryButtonsInNotes: [...document.querySelectorAll('.note button')].filter(b => {
                const bg = getComputedStyle(b).backgroundColor; return bg === getComputedStyle(document.querySelector('.actionbar button.primary') || b).backgroundColor && b.className.includes('primary');
            }).length};
}"""

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    for width in (1440, 1280):
        page = browser.new_page(viewport={"width": width, "height": 1300})
        for theme in ("dark", "light"):
            set_theme(theme)
            page.goto(BASE + "/jobs/1")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(700)
            print(width, theme, json.dumps(page.evaluate(GAPS)))
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                page.add_style_tag(content=".actionbar{display:none!important}")
                page.wait_for_timeout(300)
                box = page.query_selector(".sheet").bounding_box()
                # The notes hang in the margin to the right of the sheet, so shoot the sheet and the margin.
                page.screenshot(path=str(OUT / f"cv-{width}-{theme}.png"),
                                clip={"x": max(box["x"] - 20, 0), "y": box["y"] - 10,
                                      "width": min(box["width"] + 300, width), "height": box["height"] + 140})
        page.close()
    set_theme("dark")
