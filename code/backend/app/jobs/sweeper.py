"""Run the timeout sweeper: in the API process, or once from the command line.

    python -m app.jobs.sweeper --once     # one pass, then exit (cron-friendly)
    python -m app.jobs.sweeper            # loop every SWEEPER_INTERVAL_SECONDS

The API starts the loop in a background thread when SWEEPER_ENABLED is true.
Running more than one sweeper is safe: every step re-checks state under the
contract row lock.
"""

import argparse
import logging
import threading
import time

from app.core.config import settings
from app.db.session import SessionLocal
from app.services import sweeper_service

log = logging.getLogger(__name__)


def run_once() -> dict[str, int]:
    with SessionLocal() as db:
        result = sweeper_service.sweep(db)
    if any(result.values()):
        log.info("sweeper: %s", result)
    return result


_last_pass = 0.0
_pass_lock = threading.Lock()


def run_if_due() -> None:
    """For hosts with no background process: at most one pass per
    SWEEPER_INTERVAL_SECONDS per process, never blocking a second request
    while one is already running. Failures are logged, never raised."""
    global _last_pass
    if time.monotonic() - _last_pass < settings.sweeper_interval_seconds:
        return
    if not _pass_lock.acquire(blocking=False):
        return
    try:
        _last_pass = time.monotonic()
        run_once()
    except Exception:
        log.exception("on-request sweeper pass failed")
    finally:
        _pass_lock.release()


def run_forever(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            run_once()
        except Exception:
            log.exception("sweeper pass failed")
        stop.wait(settings.sweeper_interval_seconds)


def start_background() -> tuple[threading.Thread, threading.Event]:
    stop = threading.Event()
    thread = threading.Thread(target=run_forever, args=(stop,), name="sweeper", daemon=True)
    thread.start()
    return thread, stop


def main() -> None:
    parser = argparse.ArgumentParser(description="CampusGig timeout sweeper")
    parser.add_argument("--once", action="store_true", help="run a single pass and exit")
    args = parser.parse_args()
    if args.once:
        print(run_once())
    else:
        run_forever(threading.Event())


if __name__ == "__main__":
    main()
