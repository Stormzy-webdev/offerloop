"""Walk through every screen of the demo server (invented data only) and capture screenshots + a few
measurements for a design review. Usage: python design_tour.py <out folder> <port>"""
import json
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
BASE = f"http://127.0.0.1:{sys.argv[2]}"
notes: dict[str, object] = {}
console_errors: list[str] = []


def set_theme(theme: str) -> None:
    settings = json.load(urllib.request.urlopen(f"{BASE}/api/settings"))
    settings["theme"] = theme
    req = urllib.request.Request(f"{BASE}/api/settings", data=json.dumps(settings).encode(), method="PUT",
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req)


def measure(page, name: str) -> None:
    notes[name] = page.evaluate("""() => {
        const wide = [...document.querySelectorAll('body *')].filter(el => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.right > window.innerWidth + 1 && getComputedStyle(el).position !== 'fixed';
        }).slice(0, 5).map(el => el.className || el.tagName);
        return {
            pageScrollsSideways: document.documentElement.scrollWidth > window.innerWidth,
            elementsPastRightEdge: wide,
            topbarHeight: document.querySelector('.topbar')?.getBoundingClientRect().height,
        };
    }""")


def shot(page, name: str, path: str | None = None, wait: int = 700) -> None:
    if path is not None:
        page.goto(BASE + path)
        page.wait_for_load_state("networkidle")
    page.wait_for_timeout(wait)
    page.screenshot(path=str(OUT / f"{name}.png"))
    measure(page, name)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.on("console", lambda m: m.type == "error" and console_errors.append(m.text))
    page.on("pageerror", lambda e: console_errors.append(str(e)))

    set_theme("dark")
    shot(page, "01-home-dark", "/")
    # keyboard focus: tab a few times and look at the ring
    for _ in range(4):
        page.keyboard.press("Tab")
    shot(page, "02-home-focus", wait=200)

    shot(page, "03-job-top", "/jobs/1")
    notes["job-layout"] = page.evaluate("""() => {
        const q = s => document.querySelector(s)?.getBoundingClientRect();
        return {sheetTop: q('.sheet')?.top, stepsTop: q('.steps')?.top, actionbarTop: q('.actionbar')?.top,
                notices: document.querySelectorAll('.job .notice').length,
                panelsInSideColumn: document.querySelectorAll('.job-side > *').length,
                sheetWidth: q('.sheet')?.width, paperLineHeights: [...document.querySelectorAll('.sheet .paper')].length};
    }""")
    page.evaluate("document.querySelector('.job').scrollTo(0, 700)")
    shot(page, "04-job-middle", wait=300)
    page.evaluate("document.querySelector('.job').scrollTo(0, 99999)")
    shot(page, "05-job-bottom", wait=300)
    page.evaluate("document.querySelector('.job').scrollTo(0, 0)")
    page.click("button.checklist-button")
    shot(page, "06-job-checklist-open", wait=300)

    # The Write and Track tabs (keys 2 and 3). The tab is remembered per job, so go back to Tailor (key 1).
    shot(page, "06b-job-write", "/jobs/1")
    page.keyboard.press("2")
    shot(page, "06b-job-write", wait=300)
    page.keyboard.press("3")
    shot(page, "06c-job-track", wait=300)
    page.keyboard.press("1")

    shot(page, "07-job-applied", "/jobs/2")
    shot(page, "08-job-unanalysed", "/jobs/6")
    shot(page, "09-pipeline", "/pipeline")
    shot(page, "10-stats", "/stats")
    shot(page, "11-master-cv", "/cv")
    shot(page, "12-settings", "/settings")
    page.goto(BASE + "/")
    page.wait_for_load_state("networkidle")
    page.click("button[aria-label=Answers]")
    shot(page, "13-answers-drawer", wait=500)
    page.keyboard.press("Escape")
    page.keyboard.press("?")
    shot(page, "14-shortcuts", wait=300)
    page.keyboard.press("Escape")

    set_theme("light")
    shot(page, "15-home-light", "/")
    shot(page, "16-job-light", "/jobs/1")
    set_theme("dark")

    for width, height, label in ((1280, 720, "laptop"), (1024, 768, "small"), (390, 844, "phone")):
        page.set_viewport_size({"width": width, "height": height})
        shot(page, f"17-job-{label}", "/jobs/1")
        shot(page, f"18-home-{label}", "/")
    browser.close()

(OUT / "notes.json").write_text(json.dumps({"measurements": notes, "console_errors": console_errors}, indent=1), encoding="utf-8")
print("captured", len(list(OUT.glob("*.png"))), "screens; console errors:", len(console_errors))
