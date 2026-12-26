"""Record docs/demo.gif: one job going from open, to PDF, to applied. Invented data only.

It takes a still picture after each step and joins them into a GIF, so text stays sharp and the file small.
Needs a FRESH demo folder each time (the recording marks the job applied) and Pillow:

    backend\\.venv\\Scripts\\python -m pip install -r backend\\requirements-dev.txt
    backend\\.venv\\Scripts\\python scripts\\load_demo.py <empty folder>
    backend\\.venv\\Scripts\\python scripts\\add_demo_jobs.py <same folder>
    (start the backend with OFFERLOOP_DATA_DIR set to that folder, see README "Development")
    backend\\.venv\\Scripts\\python -X utf8 scripts\\record_demo.py <port> [output.gif]
"""

from __future__ import annotations

import base64
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import Locator, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PORT = int(sys.argv[1])
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "demo.gif"
BASE = f"http://127.0.0.1:{PORT}"
DEMO_NAME = "Thandi Mokoena"  # the invented person in the demo data
WIDTH = 1100  # the GIF's width; the window is 1280 wide

# A drawn mouse pointer, because browser screenshots don't include the real one.
POINTER = """() => {
    const el = document.createElement('div');
    el.id = 'rec-pointer';
    el.style.cssText = 'position:fixed;z-index:99999;left:640px;top:360px;pointer-events:none';
    el.innerHTML = '<svg width="24" height="30" viewBox="0 0 16 20"><path d="M1 1v15l4-4 3 7 3-1-3-7h6z" ' +
        'fill="white" stroke="black" stroke-width="1.2"/></svg>';
    document.body.append(el);
}"""

frames: list[Image.Image] = []
durations: list[int] = []  # how long each frame stays on screen, in milliseconds


def check_demo_data() -> None:
    """Refuse to film anything but the invented person, so a wrong port can't record a real CV."""
    with urllib.request.urlopen(f"{BASE}/api/cv/contact") as reply:
        if DEMO_NAME not in json.dumps(json.load(reply), ensure_ascii=False):
            sys.exit(f"Port {PORT} isn't serving the demo data. Nothing was recorded.")


def save_gif() -> None:
    # One shared palette, built from every frame, so colours don't flicker between frames.
    sheet = Image.new("RGB", (frames[0].width, sum(f.height for f in frames)))
    for i, frame in enumerate(frames):
        sheet.paste(frame, (0, i * frame.height))
    palette = sheet.quantize(colors=128, dither=Image.Dither.NONE)
    flat = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    flat[0].save(OUT, save_all=True, append_images=flat[1:], duration=durations, loop=0, optimize=True)


check_demo_data()
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1280, "height": 720})

    # Ask the browser for the picture directly: page.screenshot() pushes the PDF viewer's page off centre.
    browser_tools = page.context.new_cdp_session(page)

    def snap(hold_ms: int) -> None:
        picture = browser_tools.send("Page.captureScreenshot", {"format": "png"})["data"]
        image = Image.open(io.BytesIO(base64.b64decode(picture))).convert("RGB")
        frames.append(image.resize((WIDTH, image.height * WIDTH // image.width), Image.Resampling.LANCZOS))
        durations.append(hold_ms)

    def point_at(target: Locator) -> None:
        """Glide the drawn pointer to a button in a few frames."""
        box = target.bounding_box()
        end = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        start = page.evaluate("(() => { const s = document.getElementById('rec-pointer').style;"
                              " return [parseFloat(s.left), parseFloat(s.top)]; })()")
        for step in (0.4, 0.75, 1):
            x, y = (a + (b - a) * step for a, b in zip(start, end))
            page.evaluate("([x, y]) => { const s = document.getElementById('rec-pointer').style;"
                          " s.left = x + 'px'; s.top = y + 'px'; }", [x, y])
            snap(90)
        durations[-1] = 500

    def click(target: Locator, hold_ms: int, wait_ms: int = 600) -> None:
        point_at(target)
        target.click()
        page.wait_for_timeout(wait_ms)
        snap(hold_ms)

    page.goto(BASE + "/")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)
    page.evaluate(POINTER)
    snap(2500)

    click(page.locator("a[href='/jobs/1']").first, 4000, wait_ms=1200)
    click(page.get_by_role("button", name="Accept", exact=True).first, 1800)  # the headline
    click(page.get_by_role("button", name="Accept 3 that pass"), 1800)
    # One line is left: it claims a number the facts don't have, so the fact check blocked it.
    blocked = page.locator(".note", has_text="Blocked by the fact check")
    click(page.locator("button.checklist-button"), 3500)
    click(page.get_by_role("button", name="Show line").first, 4500, wait_ms=1200)
    click(blocked.get_by_role("button", name="Keep original"), 2500)
    # The list must notice the fixes by itself. It once kept showing problems that were already solved.
    expect(page.locator("button.checklist-button")).not_to_contain_text("to fix")
    expect(page.locator(".actionbar")).not_to_contain_text("blocked line")
    make = page.get_by_role("button", name="Make PDF")
    point_at(make)
    make.click()
    page.get_by_role("button", name="Preview").wait_for(timeout=60_000)
    page.wait_for_timeout(500)
    snap(2000)
    click(page.get_by_role("button", name="Preview"), 4000, wait_ms=3000)
    click(page.get_by_role("button", name="Close").first, 800)
    click(page.get_by_role("button", name="Mark applied"), 3500)
    click(page.locator("nav[aria-label=Main]").get_by_role("link", name="Pipeline"), 4000, wait_ms=1000)
    browser.close()

save_gif()
print(f"{OUT}: {len(frames)} frames, {sum(durations) / 1000:.0f} s, {OUT.stat().st_size / 1e6:.1f} MB")
