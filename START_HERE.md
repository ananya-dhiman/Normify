# Start here

Coming back after a break? Everything below is already done and saved. You
only need the two commands in "Running it".

---

## Running it

Two PowerShell terminals in VS Code, both stay open.

**Terminal 1, backend:**

```powershell
cd C:\Users\aditi\OneDrive\Desktop\Normify\backend
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload --port 8000
```

Wait for `Application startup complete`.

**Terminal 2, frontend:**

```powershell
cd C:\Users\aditi\OneDrive\Desktop\Normify\frontend
npm run dev
```

Open <http://localhost:5173>.

That is the whole startup. No install, no seeding, no scraping. The database
(`backend\normify.db`) and your browser profile both persist, so the app comes
back with the data it had.

---

## Verify it in 20 seconds

| Check | Where | Expected |
|---|---|---|
| Backend alive | <http://localhost:8000/health> | `"stores_user_data": false` |
| Data present | <http://localhost:8000/policies> | `"total": 32` or more |
| App works | <http://localhost:5173> | Dashboard with a non-zero pending count |
| Real data | Dashboard, circulars list | FSSAI entries with **no** SAMPLE badge |

---

## Everything that was changed

All of this is applied already. The list is here so you can confirm a file
survived, not so you can redo it.

### Replaced

| File | What changed |
|---|---|
| `backend\requirements.txt` | Version floors instead of exact pins. The old pins had no Python 3.13 wheels, so pip tried to compile lxml and pydantic-core from source and failed on the missing C++ compiler. |
| `backend\ingest.py` | Stopped DistilBERT retraining once per document; added `--train-classifier` and `--reclassify`; the `--limit` now applies before PDF download; `--stats` sorts by publication date and marks sample rows. |
| `backend\scrapers\fssai_scraper.py` | Rewritten for Selenium. FSSAI became a React app, so plain HTTP gets an empty 3 KB shell. Also moved to the new `/food-law/notifications` route and clicks Next instead of using `?pages=N`, which the app ignores. |
| `backend\models.py` | Added the `scrape_runs` table so crawl outcomes are recorded. |
| `backend\main.py` | Registered the `/runs` endpoints. |

### Added

| File | Purpose |
|---|---|
| `backend\requirements-lite.txt` | Same as requirements.txt minus the ~2 GB ML stack. |
| `backend\diagnose_scraper.py` | Tells you *why* a scraper returned nothing: unreachable, JavaScript-rendered, or layout changed. |
| `backend\scrapers\fssai_parse.py` | Layout-agnostic extraction, split out so it can be tested without a browser. |
| `backend\scrapers\fssai_parse_test.py` | 26 offline checks. |
| `backend\scrapers\fixtures\fssai_live_2026-09.html` | Snapshot of the real FSSAI page, used by those tests. |
| `backend\pipeline\build_training_set.py` | Builds a training corpus from Indian regulatory text: the rulebook, the category vocabularies, and scraped circulars. |
| `backend\pipeline\tfidf_classifier.py` | The TF-IDF + logistic regression baseline the study promises for Evaluation 1. 0.82 accuracy under grouped cross-validation. |
| `backend\pipeline\classifier_test.py` | 12 checks, including a guard against reintroducing the US corpus. |
| `backend\scheduler.py` | The daily crawl. APScheduler rather than Celery and Redis; the file explains why. |
| `backend\api\runs.py` | `GET /runs` and `GET /runs/health`, so a silently broken scraper is visible. |

Plus everything in the original rebuild: the local-first layer
(`frontend\src\database`, `engine`, `api`, `services`, `hooks`), the 27-rule
compliance rulebook in `backend\engine\rules.json`, the real database layer,
and the removal of the login page.

---

## Commands you might want

```powershell
# from backend\, with the venv active

python ingest.py --stats                      # what is in the database
python ingest.py --portal fssai --limit 20    # scrape FSSAI again
python ingest.py --seed                       # reload the sample fixtures
python ingest.py --seed --reclassify          # after editing rules.json
python diagnose_scraper.py mca                # check a portal that returns 0

# classifier (about 10 seconds)
python ingest.py --train-classifier           # build corpus + train TF-IDF
python pipeline\tfidf_classifier.py --evaluate     # cross-validation report
python pipeline\tfidf_classifier.py --classify "File GSTR-3B by the 20th"

# scheduler
python scheduler.py --once                    # crawl every portal now
python scheduler.py --once --portal fssai     # just one
python scheduler.py --list                    # schedule + recent run history
python scheduler.py                           # run on schedule, stays running

# tests
python scrapers\fssai_parse_test.py           # 26 parser checks
python pipeline\classifier_test.py            # 12 classifier checks
```

```powershell
# from frontend\

npm test            # 68 unit checks: rule engine, due dates, privacy
npm run test:e2e    # 22 browser checks, needs both servers running
```

After any `ingest.py` run, restart uvicorn and press **Check for updates** in
the app. SQLite keeps open connections, and the browser caches the feed
locally, so neither picks up new rows on its own.

---

## Demo path

1. Dashboard: pending count, overdue, circulars monitored.
2. My Checklist: expand an item to show the action, the penalty, why it
   applies to this profile, and the statutory citation.
3. **Show exactly what gets sent**: the literal outbound payload beside the
   withheld fields. This is the strongest thing in the project.
4. **Explain this for my business**: summarises the real PDF behind the item.
5. My Profile: toggle something, save, and watch the checklist change.
6. DevTools → Application → IndexedDB → NormifyLocal → profile: the company
   name, CIN and GSTIN are on the device. Then the Network tab: only
   `GET /health`, `GET /policies`, `GET /rules` and a `POST /summarise`
   carrying no identity.

If the checklist looks thin, the profile is the reason. Open My Profile and
confirm GST registered and Holds an FSSAI licence are both on, and that the
industry is Food & Beverage. Seventeen of the 27 rules are gated on those.

---

## Still open

- **MCA and CBIC scrapers are untested.** Run `python diagnose_scraper.py mca`
  and `cbic` to find out whether they need the same Selenium treatment FSSAI
  did.
- **DistilBERT is still trained on US Federal Register text.** Its corpus
  (`pipeline/training_data.json`) is Coast Guard notices, US Treasury
  operations and the Privacy Act of 1974, which is why it scored around 0.29
  confidence on Indian circulars. The TF-IDF baseline now in place is trained
  in-domain and classifies correctly, so nothing is blocked, but DistilBERT
  needs its corpus replaced before it is worth running.
- **Technical study corrections.** Five places where the document and the code
  disagree, the SHA-256 section being the one that contradicts your own
  Activity 7 submission.