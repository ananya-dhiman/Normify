# Archive

Code kept for reference that is no longer part of the running system.

## `legacy-flask-api/`

The repository had two parallel web applications:

- a **Flask** app (`api/app.py` + `api/routes.py`) exposing `POST /scrape/<source>`,
  used as a manual harness to run a scraper and see its JSON output, and
- a **FastAPI** app (`backend/main.py`), which is the one the technical study
  describes and the frontend actually calls.

Both were in `requirements.txt`, and `scrapers/` existed twice: once at the
repository root for the Flask app and once under `backend/`. The two copies
were already diverging.

FastAPI is now the single web framework. The scraper-harness behaviour the
Flask routes provided is served better by `backend/ingest.py`, which runs the
same scrapers and additionally classifies, dates, deduplicates and persists
what they return, so the results are inspectable through `GET /policies`
rather than only as a one-off JSON response.

Also here: `test_scraper.py` and `fssai_doc`, a scratch output file, both of
which belonged to that harness.

Nothing in this directory is imported by the running application. It can be
deleted outright; it is kept only so the earlier approach is recoverable.
