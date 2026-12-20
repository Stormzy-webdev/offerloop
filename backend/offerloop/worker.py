"""The analysis worker: one background thread that runs queued analyses one at a time.

One at a time on purpose: parallel calls would burn Pro usage faster and
gain nothing for one person. While it runs, the API stays responsive, so
the user can leave the screen or paste the next job.

For each analysis:
- check the daily limit (each attempt counts, including the retry),
- run the engine,
- validate the reply; if invalid, retry once, then give up with a clear error.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from pathlib import Path

from .ai.engine import AIEngine, AIError
from .ai.prompt import build_prompt, with_failures
from .analyses import fail_leftovers, get_analysis, mark_done, mark_failed, mark_running, store_reply, validate_reply
from .config import personal_rules
from .cv.facts import FactSet, get_version
from .domain.cvrules import check_reply, repair_reply
from .db import connect
from .jobs import get_job
from .postprocess import finish_analysis
from .questions import answered_questions
from .settings import get_settings
from .usage import calls_today, finish_call, record_call

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2  # the first try plus one retry if the reply is invalid


class AnalysisWorker:
    def __init__(self, db_path: Path, engine_factory: Callable[[], AIEngine]):
        self.db_path = db_path
        self.engine_factory = engine_factory
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._cancel_events: dict[int, threading.Event] = {}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.current_id: int | None = None

    # ---- lifecycle -----------------------------------------------------
    def start(self) -> None:
        conn = connect(self.db_path)
        try:
            leftovers = fail_leftovers(conn)
            if leftovers:
                log.info("Marked %s unfinished analyses from the last run as failed", leftovers)
        finally:
            conn.close()
        self._thread = threading.Thread(target=self._loop, name="analysis-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            for event in self._cancel_events.values():
                event.set()
        self._queue.put(None)  # wakes the loop so it can exit
        if self._thread:
            self._thread.join(timeout=10)

    # ---- used by the API -----------------------------------------------
    def submit(self, analysis_id: int) -> None:
        with self._lock:
            self._cancel_events[analysis_id] = threading.Event()
        self._queue.put(analysis_id)

    def cancel(self, analysis_id: int) -> bool:
        """Cancel a queued or running analysis. Returns False if it isn't waiting or running."""
        with self._lock:
            event = self._cancel_events.get(analysis_id)
        if event is None:
            return False
        event.set()
        return True

    @property
    def busy(self) -> bool:
        """True while anything is queued or running (the launcher won't shut down then)."""
        with self._lock:
            return bool(self._cancel_events)

    # ---- the loop ------------------------------------------------------
    def _loop(self) -> None:
        while True:
            analysis_id = self._queue.get()
            if analysis_id is None:
                return
            try:
                self._process(analysis_id)
            except Exception:  # never let one bad analysis kill the worker
                log.exception("Analysis %s crashed", analysis_id)
                conn = connect(self.db_path)
                try:
                    mark_failed(conn, analysis_id, AIError("failed", "Something went wrong inside Offerloop. See the log."))
                finally:
                    conn.close()
            finally:
                with self._lock:
                    self._cancel_events.pop(analysis_id, None)
                self.current_id = None

    def _process(self, analysis_id: int) -> None:
        with self._lock:
            cancel = self._cancel_events.get(analysis_id, threading.Event())
        conn = connect(self.db_path)
        try:
            analysis = get_analysis(conn, analysis_id)
            if analysis is None or analysis.status != "queued":
                return
            if cancel.is_set():  # cancelled while waiting in the queue
                mark_failed(conn, analysis_id, AIError("cancelled", "Analysis cancelled."))
                return

            job = get_job(conn, analysis.job_id)
            version = get_version(conn, analysis.fact_version_id)
            assert job is not None and version is not None
            settings = get_settings(conn)
            facts = FactSet(facts=version.facts)
            prompt = build_prompt(job.raw_text, facts, analysis.model or settings.model, answered_questions(conn),
                                  personal_rules(self.db_path.parent))

            self.current_id = analysis_id
            mark_running(conn, analysis_id)
            engine = self.engine_factory()
            last_error: AIError | None = None
            held = None   # a valid reply that broke some CV rules, kept while the one retry runs

            def accept(result, raw_output: str) -> None:
                store_reply(conn, analysis_id, result, raw_output)
                finish_analysis(conn, analysis_id)  # score, tailored CV lines, fact checks
                mark_done(conn, analysis_id)        # last, so "done" always comes with results

            for attempt in range(1, MAX_ATTEMPTS + 1):
                if calls_today(conn) >= settings.daily_limit:
                    if held is not None:   # no call left for the retry: keep the first reply
                        accept(*held)
                        return
                    raise AIError(
                        "daily_limit",
                        f"You've used today's {settings.daily_limit} Claude calls. The count resets at midnight; "
                        "you can raise the limit in Settings or use 'Copy prompt'.",
                    )
                call_id = record_call(conn, analysis_id, attempt)
                try:
                    reply = engine.run(prompt, cancel)
                    result = validate_reply(reply.data)
                except AIError as error:
                    finish_call(conn, call_id, error.kind)
                    if held is not None:   # the retry failed: the first reply is still usable
                        log.warning("Analysis %s: retry failed (%s), keeping the first reply", analysis_id, error.kind)
                        accept(*held)
                        return
                    if error.kind == "invalid_reply" and attempt < MAX_ATTEMPTS and not cancel.is_set():
                        log.warning("Analysis %s: invalid reply, retrying once", analysis_id)
                        last_error = error
                        continue
                    raise
                finish_call(conn, call_id, "ok")

                # Fix what code can (a missing role or project, an empty heading), then check the hard rules.
                result, repairs = repair_reply(result, facts)
                failures = check_reply(result, facts, result.job.title or job.title or "")
                if repairs:
                    log.info("Analysis %s repaired: %s", analysis_id, "; ".join(repairs))
                if failures and attempt < MAX_ATTEMPTS and not cancel.is_set():
                    log.warning("Analysis %s broke %s CV rule(s), retrying once", analysis_id, len(failures))
                    held = (result, reply.raw_output)
                    prompt = with_failures(prompt, failures)
                    continue
                # Whatever still fails is shown on the Job screen, not hidden.
                accept(result, reply.raw_output)
                return
            raise last_error or AIError("failed", "No reply.")
        except AIError as error:
            if error.kind == "invalid_reply":
                error.message += " Try again, or use 'Copy prompt' to run it in the Claude app."
            mark_failed(conn, analysis_id, error)
        finally:
            conn.close()
