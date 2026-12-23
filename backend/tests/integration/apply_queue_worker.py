"""One `submitter` process for test_apply_queue_pg.py. It is a real `Worker` with the real
AdvisoryLock, the real browser and the real Greenhouse fill and submit actions.

The test sets these parts: the clock (a file with seconds after NOW), the vacancy and the form
(harness `Form`), and a URL check that permits the local form server only.

  python -m backend.tests.integration.apply_queue_worker <schema> <dir> <name>

Env: TEST_PG_URL, JN_HOLD (a step: the process waits there until <dir>/release exists),
JN_ROUND_SECONDS (the sleep of one round, default: the sleep of production).
The events of the process are in <dir>/<name>.events, one line for each.
"""
import asyncio
import logging
import os
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import create_engine

from backend.apply import submit_run, worker
from backend.models import db as models
from backend.scraper._shared.url_safety import UnsafeURLError
from backend.tests.apply_submit_harness import Form
from backend.tests.test_apply_worker_loop import NOW

STEPS = ("read_vacancy", "read_form", "fill", "filled", "submit", "clicked", "recognize")


async def _local_url_only(url):
    if not url.startswith("http://127.0.0.1:"):
        raise UnsafeURLError("the test permits the local form server only")


def _end_with_the_parent(parent):
    """No process stays if pytest stops without its cleanup."""
    while os.getppid() == parent:
        time.sleep(0.5)
    os._exit(3)


def main(schema, folder, name):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    threading.Thread(target=_end_with_the_parent, args=(os.getppid(),), daemon=True).start()
    folder = Path(folder)
    hold, round_seconds = os.getenv("JN_HOLD"), os.getenv("JN_ROUND_SECONDS")
    engine = create_engine(os.environ["TEST_PG_URL"],
                           connect_args={"options": f"-csearch_path={schema}"})
    models.engine = engine
    models.SessionLocal.configure(bind=engine)
    submit_run.assert_public_http_url_async = _local_url_only

    def note(event):
        with open(folder / f"{name}.events", "a", encoding="utf-8") as events:
            events.write(f"{event}\n")

    async def at(step):
        note(step)
        while step == hold and not (folder / "release").exists():
            await asyncio.sleep(0.05)

    form = Form()
    for step in STEPS:
        form.on(step, lambda step=step: at(step))

    async def sleep(seconds):
        note("round")
        await asyncio.sleep(float(round_seconds) if round_seconds else seconds)

    def clock():
        return NOW + timedelta(seconds=float((folder / "clock").read_text()))

    runner = worker.Worker(worker.AdvisoryLock(engine), clock=clock, sleep=sleep,
                           get_adapter=form.adapter, read_vacancy=form.read_vacancy)
    sys.exit(0 if asyncio.run(worker.serve(runner)) else 1)


if __name__ == "__main__":
    main(*sys.argv[1:])
