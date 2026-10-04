"""
scheduler.py — runs the crawl on a schedule.

Section 3.2.3 of the technical study shows a Celery beat schedule. This is
that schedule, built on APScheduler instead, and the substitution is
deliberate rather than a shortcut:

  - Celery needs a message broker. Redis has no supported Windows build, so
    every developer on this project would need WSL or Docker running before
    the scraper could fire once. APScheduler needs nothing.
  - Celery's default worker pool does not run on Windows at all; it needs
    --pool=solo, at which point its concurrency model is gone and it is
    doing what APScheduler does with more moving parts.
  - The work here is four scrapes a day. Celery is built for distributing
    thousands of tasks across machines. Nothing in this project is near
    that, and a broker plus a worker plus a beat process is three services
    to keep alive in exchange for capacity nobody uses.

If the scrape ever does need to fan out across machines, Celery becomes the
right answer and the job bodies below move over unchanged, because each one
is an ordinary function call.

Every run is recorded in the scrape_runs table, so a portal that silently
starts returning nothing is visible through GET /runs rather than only in a
terminal that has since been closed. FSSAI's redesign broke its scraper for
some time while it reported "0 items found" and kept going; this is the
instrumentation that makes that state noticeable.

Usage
    python scheduler.py                  # run on the schedule, stay running
    python scheduler.py --once           # run every portal now, then exit
    python scheduler.py --once --portal fssai
    python scheduler.py --list           # show the schedule and recent runs
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from db import SessionLocal, init_db  # noqa: E402
from models import ScrapeRun  # noqa: E402

LOG_PATH = BACKEND_DIR / "scheduler.log"

# Staggered so four browsers do not start at once and so a portal seeing our
# traffic sees it spread out. Times are local to the machine running this.
SCHEDULE = {
    "fssai": {"hour": 2, "minute": 0, "limit": 30},
    "cbic": {"hour": 2, "minute": 20, "limit": 30},
    "mca": {"hour": 2, "minute": 40, "limit": 30},
    "gst": {"hour": 3, "minute": 0, "limit": 30},
}

# Digests go out after the night's crawls have finished, not before, or they
# would describe yesterday's data. The weekly one runs Monday morning.
DIGEST_SCHEDULE = {
    "daily": {"hour": 7, "minute": 0, "day_of_week": None},
    "weekly": {"hour": 7, "minute": 30, "day_of_week": "mon"},
}

# Sending is off unless the environment asks for it. A scheduler left running
# on a developer machine must not email real subscribers, and SMTP
# credentials are the thing most likely to be absent, so the safe state is
# the default state.
SEND_DIGESTS = os.getenv("NORMIFY_SEND_DIGESTS", "").lower() in ("1", "true", "yes")


def run_digest(frequency: str) -> dict:
    """
    Sends the digest for one cadence. Never raises, for the same reason
    run_portal does not: one failure must not take the scheduler down and
    strand every job after it.
    """
    import digest

    log.info(f"digest {frequency}: starting "
             f"({'sending' if SEND_DIGESTS else 'dry run'})")
    try:
        result = digest.run(frequency=frequency, send=SEND_DIGESTS,
                            verbose=False)
        log.info(f"digest {frequency}: {result['sent']} sent, "
                 f"{result['empty']} had nothing new")
        return result
    except Exception as exc:  # noqa: BLE001
        log.error(f"digest {frequency}: failed. {type(exc).__name__}: {exc}")
        return {"sent": 0, "skipped": 0, "empty": 0}


def _setup_logging() -> logging.Logger:
    logger = logging.getLogger("normify.scheduler")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s",
                            "%Y-%m-%d %H:%M:%S")
    for handler in (logging.StreamHandler(sys.stdout),
                    logging.FileHandler(LOG_PATH, encoding="utf-8")):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    return logger


log = _setup_logging()


# ------------------------------------------------------------------- job --
def run_portal(portal: str, limit: int = 30, trigger: str = "scheduled") -> dict:
    """
    Scrapes one portal and records the outcome.

    Never raises. A scheduled job that throws takes the scheduler down with
    it and the remaining portals never run, so failure is caught, recorded
    with its message, and reported.
    """
    import ingest

    session = SessionLocal()
    run = ScrapeRun(portal=portal.upper(), trigger=trigger, status="running")
    session.add(run)
    session.commit()
    run_id = run.id
    session.close()

    started = time.time()
    log.info(f"{portal}: starting ({trigger})")

    found = added = 0
    status = "ok"
    error = None

    try:
        records = ingest.scrape_portal(portal, limit, raise_errors=True)
        found = len(records)

        if not records:
            # Distinguished from an error on purpose. A portal that returns
            # nothing without failing is the dangerous case: it looks fine.
            status = "empty"
            log.warning(f"{portal}: returned no records. The site may have "
                        f"changed. Run: python diagnose_scraper.py {portal}")
        else:
            ingest.sync_categories()
            stages = ingest.load_pipeline()
            result = ingest.persist(records, stages)
            added = result["added"]
            log.info(f"{portal}: {found} found, {added} new, "
                     f"{result['skipped']} already known")
    except Exception as exc:  # noqa: BLE001
        status = "error"
        error = f"{type(exc).__name__}: {exc}"
        log.error(f"{portal}: failed. {error}")

    duration = round(time.time() - started, 1)

    session = SessionLocal()
    try:
        row = session.get(ScrapeRun, run_id)
        if row is not None:
            row.finished_at = datetime.now(timezone.utc)
            row.status = status
            row.items_found = found
            row.items_added = added
            row.duration_seconds = duration
            row.error = error
            session.commit()
    finally:
        session.close()

    log.info(f"{portal}: {status} in {duration}s")
    return {"portal": portal, "status": status, "found": found,
            "added": added, "seconds": duration}


# ------------------------------------------------------------- scheduling --
def build_scheduler():
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BlockingScheduler(timezone="Asia/Kolkata")

    for portal, cfg in SCHEDULE.items():
        scheduler.add_job(
            run_portal,
            CronTrigger(hour=cfg["hour"], minute=cfg["minute"]),
            args=[portal, cfg["limit"]],
            id=f"scrape-{portal}",
            name=f"Scrape {portal.upper()}",
            # One at a time: a slow scrape must not be started again while
            # the previous one is still going.
            max_instances=1,
            # If the machine was asleep at 2am, run within the hour rather
            # than skipping the day entirely.
            misfire_grace_time=3600,
            coalesce=True,
        )

    for frequency, cfg in DIGEST_SCHEDULE.items():
        trigger_args = {"hour": cfg["hour"], "minute": cfg["minute"]}
        if cfg["day_of_week"]:
            trigger_args["day_of_week"] = cfg["day_of_week"]
        scheduler.add_job(
            run_digest,
            CronTrigger(**trigger_args),
            args=[frequency],
            id=f"digest-{frequency}",
            name=f"Send {frequency} digest",
            max_instances=1,
            misfire_grace_time=3600,
            coalesce=True,
        )

    return scheduler


def show_status() -> None:
    init_db()
    print("\nschedule (Asia/Kolkata):\n")
    for portal, cfg in SCHEDULE.items():
        print(f"  {portal:8} {cfg['hour']:02d}:{cfg['minute']:02d} daily, "
              f"up to {cfg['limit']} items")
    for frequency, cfg in DIGEST_SCHEDULE.items():
        when = (f"{cfg['day_of_week']} " if cfg["day_of_week"] else "daily ")
        print(f"  {'digest':8} {cfg['hour']:02d}:{cfg['minute']:02d} {when}"
              f"({frequency})")
    print(f"\n  digest sending is "
          f"{'ON' if SEND_DIGESTS else 'OFF (dry run)'}. "
          f"Set NORMIFY_SEND_DIGESTS=1 to enable.")

    session = SessionLocal()
    try:
        runs = list(session.scalars(
            select(ScrapeRun).order_by(ScrapeRun.started_at.desc()).limit(12)
        ))
        if not runs:
            print("\nno runs recorded yet. Try: python scheduler.py --once\n")
            return

        print(f"\nlast {len(runs)} runs:\n")
        print(f"  {'when':17} {'portal':8} {'status':8} {'found':>6} "
              f"{'new':>5} {'secs':>6}")
        print("  " + "-" * 56)
        for r in runs:
            when = r.started_at.strftime("%d %b %H:%M") if r.started_at else "?"
            flag = {"ok": "", "empty": "  <- returned nothing",
                    "error": "  <- failed"}.get(r.status, "")
            print(f"  {when:17} {r.portal:8} {r.status:8} "
                  f"{r.items_found:>6} {r.items_added:>5} "
                  f"{r.duration_seconds or 0:>6.1f}{flag}")
            if r.error:
                print(f"      {r.error[:76]}")
        print()
    finally:
        session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Normify crawl scheduler")
    parser.add_argument("--once", action="store_true",
                        help="run now instead of waiting for the schedule")
    parser.add_argument("--portal", help="with --once, run just this portal")
    parser.add_argument("--limit", type=int, help="override the item limit")
    parser.add_argument("--list", action="store_true",
                        help="show the schedule and recent runs, then exit")
    args = parser.parse_args()

    init_db()

    if args.list:
        show_status()
        return

    if args.once:
        portals = [args.portal] if args.portal else list(SCHEDULE)
        results = []
        for portal in portals:
            if portal not in SCHEDULE:
                log.error(f"unknown portal '{portal}'. "
                          f"Known: {', '.join(SCHEDULE)}")
                continue
            limit = args.limit or SCHEDULE[portal]["limit"]
            results.append(run_portal(portal, limit, trigger="manual"))

        print("\nsummary:")
        for r in results:
            print(f"  {r['portal']:8} {r['status']:8} "
                  f"{r['found']:>4} found, {r['added']:>4} new, "
                  f"{r['seconds']:>6.1f}s")
        print()
        return

    scheduler = build_scheduler()
    log.info("scheduler starting")
    for job in scheduler.get_jobs():
        log.info(f"  {job.name}: next run {job.next_run_time}")
    log.info(f"logging to {LOG_PATH.name}. Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("scheduler stopped")


if __name__ == "__main__":
    main()
