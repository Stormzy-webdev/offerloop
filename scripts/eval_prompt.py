r"""Run the evaluation adverts through the real Claude engine and write a report.

    backend\.venv\Scripts\python -X utf8 scripts\eval_prompt.py            run (asks first, spends Claude calls)
    backend\.venv\Scripts\python -X utf8 scripts\eval_prompt.py --compare OLD.json NEW.json

The adverts and the people are invented (backend/tests/fixtures). Each advert uses one Claude call, two if the
retry is needed. The run happens in a temporary data folder, so it never touches your own jobs or Master CV, but
the calls use your Claude Pro allowance, so the script checks the daily limit first (the app won't show them).
Reports go to private/evals/ (that folder is ignored by git).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from offerloop.ai.prompt import PROMPT_VERSION  # noqa: E402
from offerloop.db import connect  # noqa: E402
from offerloop.evals import EvalReport, accept_suggestions, compare, load_report, person_facts, render_markdown, save_report, score_view  # noqa: E402
from offerloop.main import create_app  # noqa: E402
from offerloop.paths import DataPaths, data_paths  # noqa: E402
from offerloop.settings import get_settings  # noqa: E402
from offerloop.usage import calls_today  # noqa: E402

FIXTURES = ROOT / "backend" / "tests" / "fixtures"
ADVERTS = sorted((FIXTURES / "evals").glob("*.txt"))


def real_calls_left() -> int:
    """How many calls are left today in your real data folder (read only)."""
    paths = data_paths()
    if not paths.db.exists():
        return 15
    conn = connect(paths.db)
    try:
        return get_settings(conn).daily_limit - calls_today(conn)
    finally:
        conn.close()


def run_one(client: TestClient, advert: Path) -> tuple[dict, int, float]:
    job_id = client.post("/api/jobs", json={"raw_text": advert.read_text(encoding="utf-8")}).json()["job"]["id"]
    started = time.time()
    analysis_id = client.post(f"/api/jobs/{job_id}/analyse").json()["id"]
    while True:
        status = client.get(f"/api/analyses/{analysis_id}").json()
        if status["status"] in ("done", "failed", "cancelled"):
            break
        time.sleep(2)
    seconds = time.time() - started
    if status["status"] != "done":
        raise SystemExit(f"{advert.name}: {status['status']}: {status.get('error_text') or status.get('error')}")
    view = accept_suggestions(client, job_id)   # score Claude's wording, not the original
    usage = client.get("/api/usage").json()
    return view, usage["used_today"], seconds


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare", nargs=2, metavar=("OLD", "NEW"), type=Path)
    parser.add_argument("--yes", action="store_true", help="skip the confirmation question")
    args = parser.parse_args()

    if args.compare:
        print(compare(load_report(args.compare[0]), load_report(args.compare[1])))
        return

    needed = len(ADVERTS)
    left = real_calls_left()
    print(f"{needed} adverts: {needed} Claude calls, up to {needed * 2} if every one needs the retry. {left} left today.")
    if needed > left:
        raise SystemExit("That would pass today's limit. Raise it in Settings or run fewer adverts.")
    if not args.yes and input("Run it? (y/n) ").strip().lower() != "y":
        raise SystemExit("Cancelled. Nothing was run.")

    run_all(ROOT / "private" / "evals")


def run_all(folder: Path, engine_factory=None) -> EvalReport:
    """Run every advert and write the report. The test passes a fake engine; None means real Claude calls."""
    rows, views = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        paths = DataPaths(Path(tmp) / "data")
        paths.ensure()
        app = create_app(paths, engine_factory=engine_factory)
        # The app only answers requests addressed to this computer (see guard.py).
        with TestClient(app, base_url="http://127.0.0.1") as client:
            model = client.get("/api/settings").json()["model"]
            used_before = 0
            for advert in ADVERTS:
                # Each advert has its own invented person, so their Master CV goes in first.
                assert client.put("/api/cv/facts", json={"facts": person_facts(advert)}).status_code == 200
                view, used, seconds = run_one(client, advert)
                rows.append(score_view(advert.stem, view, used - used_before, seconds))
                used_before = used
                print(f"  {advert.stem}: {rows[-1].calls} call(s), {rows[-1].hard_failures} rule(s) broken", flush=True)
                # Saved after every advert, so a failure later on doesn't waste the calls already used.
                report = EvalReport(prompt_version=PROMPT_VERSION, model=model, made_on=date.today().isoformat(), rows=rows)
                target = save_report(report, folder)
                # The full results too, to read what Claude actually wrote.
                views[advert.stem] = view
                target.with_name(target.stem + "-views.json").write_text(
                    json.dumps(views, indent=1, ensure_ascii=False), encoding="utf-8")
    print(render_markdown(report))
    print(f"Saved to {target.with_suffix('.md')}")
    return report


if __name__ == "__main__":
    main()
