"""Click through the BUILT demo and fail if it misbehaves. Build it first: npm --prefix frontend run build:demo

    backend\\.venv\\Scripts\\python -X utf8 scripts\\design\\demo_tour.py <out folder for screenshots>

It serves frontend/dist-demo under /offerloop/ (like GitHub Pages will), visits every screen, tries the writes
the demo supports, and takes screenshots in both themes at 1280 and 1024 wide. It fails on any request to
/api or outside its own folder, any response of 400 or more, any console error and any sideways scrolling.
The server runs inside this script, so there is nothing to stop afterwards.
"""
import functools
import shutil
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

ADVERT = """Junior Developer
Lantern Logistics - Durban (Hybrid)

We are looking for a junior developer to help us build small internal tools.
You will write Python and React, fix bugs and document what you change.
"""


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


problems: list[str] = []
done: list[str] = []

with tempfile.TemporaryDirectory() as site:
    shutil.copytree(ROOT / "frontend" / "dist-demo", Path(site) / "offerloop")
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    BASE = f"http://127.0.0.1:{server.server_address[1]}/offerloop/"

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        context = browser.new_context(viewport={"width": 1280, "height": 800})

        def on_request(request) -> None:
            url = request.url
            if url.startswith(("data:", "blob:", "chrome-extension:")):
                return  # the browser's own, nothing leaves the page
            if not url.startswith(BASE) or "/api" in url:
                problems.append(f"request: {url}")

        context.on("request", on_request)
        context.on("response", lambda r: r.status >= 400 and problems.append(f"{r.status}: {r.url}"))
        page = context.new_page()
        page.on("console", lambda m: m.type == "error" and problems.append(f"console: {m.text}"))
        page.on("pageerror", lambda e: problems.append(f"page error: {e}"))

        def go(hash_path: str) -> None:
            page.goto(f"{BASE}#{hash_path}")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(300)

        def shot(name: str) -> None:
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / f"{name}.png"))
            if page.evaluate("document.documentElement.scrollWidth > window.innerWidth"):
                problems.append(f"{name}: scrolls sideways")
            # A button past the window's edge is cut off even when the page itself doesn't scroll.
            cut = page.evaluate("""() => [...document.querySelectorAll('.actionbar button')]
                .filter(b => b.getBoundingClientRect().right > window.innerWidth + 1).map(b => b.textContent)""")
            if cut:
                problems.append(f"{name}: cut off: {cut}")

        def nav(label: str) -> None:
            """Use the top bar, not a fresh load: a load starts the demo again and forgets changes."""
            page.locator("nav[aria-label=Main]").get_by_role("link", name=label).click()
            page.wait_for_timeout(300)

        # ---- every screen, dark then light, at both widths ----
        screens = [("home", "/"), ("job-review", "/jobs/28"), ("job-applied", "/jobs/25"), ("job-unanalysed", "/jobs/30"),
                   ("pipeline", "/pipeline"), ("stats", "/stats"), ("master-cv", "/cv"), ("settings", "/settings")]
        for theme in ("dark", "light"):
            go("/")
            page.evaluate(f"localStorage.setItem('offerloop.theme', '{theme}')")
            for width, height in ((1280, 800), (1024, 768)):
                page.set_viewport_size({"width": width, "height": height})
                for name, path in screens:
                    go(path)
                    # A load applies the theme saved in the data (dark), so switch with the button.
                    switch = page.get_by_role("button", name="Switch to light mode")
                    if theme == "light" and switch.count():
                        switch.click()
                    shot(f"{theme}-{width}-{name}")
        done.append(f"{len(screens)} screens in 2 themes at 2 widths")

        page.set_viewport_size({"width": 1280, "height": 800})
        go("/jobs/28")
        page.reload()
        page.wait_for_load_state("networkidle")
        expect(page.locator(".job")).to_contain_text("Foxglove Health")
        done.append("reload of a deep link")

        # ---- accept a line, then Accept all ----
        proposed_before = page.locator(".steps").inner_text()
        page.locator(".sheet .note.open").first.click()
        page.locator(".sheet .note.focused button.accept").first.click()
        expect(page.locator(".steps")).not_to_have_text(proposed_before)
        shot("write-accept-line")
        done.append("accepted a line")
        page.get_by_role("button", name="Add as source").first.click()
        page.get_by_role("button", name="Override").first.click()
        shot("write-override")
        done.append("added a source and overrode the blocked line")
        page.click("button.checklist-button")
        shot("write-checklist")
        page.keyboard.press("Escape")

        # ---- make the PDF, preview it, open it ----
        page.get_by_role("button", name="Make again").click()
        page.get_by_role("button", name="Preview").click()
        shot("write-pdf-preview")
        if page.locator(".pdf-overlay").bounding_box()["height"] < page.viewport_size["height"]:
            problems.append("the PDF preview doesn't cover the window")
        href = page.get_by_role("link", name="Open in a tab").get_attribute("href")
        pdf = page.evaluate("async url => { const r = await fetch(url); return [r.status, (await r.text()).slice(0, 5)]; }", href)
        if pdf != [200, "%PDF-"]:
            problems.append(f"PDF didn't open: {pdf} {href}")
        page.get_by_role("button", name="Close").first.click()
        done.append("made the PDF and opened it")

        page.get_by_role("button", name="Mark applied").click()
        if page.get_by_role("button", name="Send anyway").count():
            page.get_by_role("button", name="Send anyway").click()
        expect(page.locator(".job")).to_contain_text("Undo")
        shot("write-applied")
        done.append("marked applied")

        # ---- the write tab and track tab ----
        page.keyboard.press("2")
        shot("job-write-tab")
        page.keyboard.press("3")
        shot("job-track-tab")
        page.keyboard.press("1")

        # ---- move a status ----
        page.locator(".job select").first.select_option("interview")
        expect(page.locator(".job select").first).to_have_value("interview")
        nav("Pipeline")
        shot("write-status-pipeline")
        nav("Jobs")
        shot("write-status-home")
        done.append("moved a status")

        # ---- answer bank ----
        page.click("button[aria-label=Answers]")
        drawer = page.get_by_role("dialog")
        add = drawer.locator("form input").last
        add.fill("Why this company?")
        add.press("Enter")
        expect(drawer).to_contain_text("Why this company?")
        shot("write-add-answer")
        page.keyboard.press("Escape")
        done.append("added an answer")

        # ---- a Master CV question, and version history ----
        nav("Master CV")
        page.get_by_role("heading", name="Do you have these?").click()  # the card starts folded
        page.get_by_role("button", name="Yes").first.click()
        page.locator(".question-form textarea").fill("Deployed a small API to a cloud host and wrote down the steps.")
        page.get_by_role("button", name="Polish (1 call)").click()
        expect(page.locator(".question-form ~ [role=alert]").first).to_contain_text("saved results only")
        shot("write-question-polish")
        page.get_by_role("button", name="Add fact").click()
        page.wait_for_timeout(500)
        shot("write-question-added")
        done.append("answered a Master CV question; Polish shows the demo message")

        # ---- settings ----
        nav("Settings")
        page.locator("input[type=number]").first.fill("9")
        page.get_by_role("button", name="Save settings").click()
        expect(page.locator(".save-bar")).to_contain_text("Settings saved")
        done.append("saved settings")

        # ---- paste a new advert ----
        nav("Jobs")
        page.evaluate("""text => {
            const data = new DataTransfer();
            data.setData('text/plain', text);
            document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
        }""", ADVERT)
        expect(page.locator(".job")).to_contain_text("This demo has saved results only")
        shot("write-paste")
        done.append("pasted an advert")
        page.get_by_role("button", name="Switch to light mode").click()
        shot("write-paste-light")

        # ---- a phone-sized window shows the hint ----
        page.set_viewport_size({"width": 390, "height": 800})
        go("/")
        expect(page.get_by_text("Best viewed on a computer.")).to_be_visible()
        page.screenshot(path=str(OUT / "phone.png"))
        browser.close()
    server.shutdown()

print("Done: " + "; ".join(done))
if problems:
    print("PROBLEMS:")
    for problem in dict.fromkeys(problems):
        print("  " + problem)
    sys.exit(1)
print("No outside or /api requests, no failed requests, no console errors, no sideways scrolling.")
