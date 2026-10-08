# Normify: evaluation demo runbook

Everything needed to set up, verify and present Normify end to end.
Branch: `feature/transformers-v2-cleanup` (has `aditi-work` merged in).
All commands are PowerShell, run from the repo root unless a step says
otherwise.

---

## 0. What we are showing, in one sentence

Normify scrapes FSSAI / GST / MCA circulars, classifies them with three
models (TF-IDF, DistilBERT topic, DistilBERT obligation), stores the
results on the server, and builds a personalised compliance checklist **in
the browser**: the company's details never reach the server.

---

## 1. One-time setup (skip any step already done on this machine)

```powershell
git checkout feature/transformers-v2-cleanup
git lfs install
git lfs pull                                   # DistilBERT weights, ~268 MB

# Backend
cd backend
python -m venv .venv                           # skip if .venv exists
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt                # torch is ~2 GB
cd ..

# Frontend
cd frontend
npm install
cd ..
```

Google Chrome must be installed: the FSSAI and GST scrapers drive it
through Selenium.

---

## 2. Models: make sure all three exist

From `backend\` with the venv active.

| Model | Check it exists | If missing, build it | Time |
|---|---|---|---|
| TF-IDF topic | `pipeline\tfidf_model.joblib` | `python ingest.py --train-classifier` | ~10 s |
| DistilBERT topic (Indian corpus) | `pipeline\bert_model\model.safetensors` | `python pipeline\bert_classifier.py` | ~10 min |
| DistilBERT obligation | `pipeline\obligation_model\model.safetensors` | `python pipeline\obligation_classifier.py` | ~25 min |

The TF-IDF model and the obligation model are **not in git** (gitignored).
They exist only on the laptop that trained them. On any other machine, run the
build commands above, TF-IDF first, because DistilBERT reads the corpus that
step creates.

---

## 3. Data: fill the database (do this the night before, not live)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1

python ingest.py --seed --reclassify   # 12 sample circulars, badged SAMPLE
python scheduler.py --once             # real crawl of every portal
python ingest.py --stats               # confirm rows WITHOUT [sample]
```

If the crawl returns nothing for a portal, `python diagnose_scraper.py mca`
(or `cbic`, `gst`, `fssai`) says why. If a portal is down, the sample rows
still make the demo work, and they are honestly badged.

After any ingest, restart uvicorn and press **Check for updates** in the app.
The browser caches circulars locally and will not see new rows otherwise.

---

## 4. Pre-flight check (morning of the demo)

```powershell
# backend tests  (from backend\)
python pipeline\classifier_test.py     # expect: 12 checks passed
python digest_test.py                  # expect: 14 checks passed
python pipeline\extractive_test.py     # expect: 20 checks passed
python scrapers\fssai_parse_test.py

# frontend tests (from frontend\)
npm test                               # expect: 44 + 24 + 8 passed
```

---

## 5. Start the app (before the evaluators arrive)

Three terminals.

```powershell
# Terminal 1: backend
cd backend; .\.venv\Scripts\Activate.ps1
uvicorn main:app --port 8000

# Terminal 2: frontend
cd frontend
npm run dev

# Terminal 3: free for demo commands
cd backend; .\.venv\Scripts\Activate.ps1
```

Open these browser tabs:

- <http://localhost:5173>: the app
- <http://localhost:8000/docs>: API
- <http://localhost:8000/policies>: stored document results
- <http://localhost:8000/health>: must show `"stores_user_data": false`

Then in the app, press **Check for updates** once.

---

## 6. The demo (~10 minutes)

### 6.1 Problem and architecture (1 min)

Show the diagram in `README.md` ("How it fits together").

> The server holds only public government data. Your company's details live
> on your device and never leave it.

### 6.2 Data in (1.5 min, Terminal 3)

```powershell
python ingest.py --stats        # circulars by portal and urgency
python scheduler.py --list      # daily schedule + run history
```

Browser: <http://localhost:8000/runs/health>. Every crawl is recorded, so a
scraper that silently breaks is visible.

Optional, only if the network is good: `python ingest.py --portal fssai --limit 3`

### 6.3 The ML pipeline (3 min, Terminal 3). The core of the evaluation.

```powershell
python pipeline\tfidf_classifier.py --evaluate
python pipeline\runner.py
python pipeline\tfidf_classifier.py --classify "File GSTR-3B by the 20th"
```

Talking points:

- **TF-IDF + logistic regression**: the baseline. **0.82** under grouped
  5-fold cross-validation.
- **DistilBERT topic**: fine-tuned on the **same Indian corpus**
  (`training_set_india.json`, 310 rows, labels food_safety / tax_compliance /
  mca_filings / other). **0.76** on held-out rules. TF-IDF wins on this
  little data, which is why it stays the default.
- **Grouped** validation: every paraphrase of one rule stays on the same side
  of the split, so the score is not inflated by near-duplicates.
- In `runner.py`, point at the holiday notice: DistilBERT gives it 47% and
  flags **NEEDS REVIEW** instead of confidently misfiling it.
- **DistilBERT obligation**: a second model answering a different question,
  *does this text impose a duty, or is it informational?* Fine-tuned on
  3,000 clauses from the real FSSAI, GST and Companies Acts, labelled by
  legal-phrasing heuristics ("shall file", "no person shall" vs "shall
  mean", "for the purposes of").

### 6.4 What the server stores (1 min, browser)

- `/policies`: each circular with `category`, `confidence`, `obligation`,
  `obligation_confidence`, `urgency`, `summary`, `provenance`.
- `/health`: `stores_user_data: false`.
- `/docs`: there is no user endpoint, no users table, no login.

### 6.5 The app (3 min, http://localhost:5173)

1. **Dashboard**: pending, overdue, circulars monitored. Each circular shows
   **Action required** or **For information** (the obligation model).
2. **My Checklist**: expand an item: action, penalty, why it applies to this
   profile, statutory citation.
3. **Show exactly what gets sent**: the literal outbound payload next to the
   withheld fields. *Slow down here; this is the strongest moment.*
4. **Explain this for my business**: summary of the real circular.
5. **My Profile**: switch "Holds an FSSAI licence" off, save, watch the
   checklist shrink.
6. **DevTools → Application → IndexedDB → NormifyLocal → profile**: company
   name, CIN, GSTIN are on the device. **Network tab**: only `GET /health`,
   `/policies`, `/rules` and one `POST /summarise` with no identity in it.

If the checklist looks thin: Profile → GST registered ON, Holds an FSSAI
licence ON, industry Food & Beverage. 17 of the 27 rules depend on these.

### 6.6 Tests (30 s)

`npm test` (76 checks) and `python pipeline\classifier_test.py` (12 checks).

### Closing line

> The server says *what* a circular is and *whether* it imposes a duty. Your
> browser decides *whether that duty is yours*.

---

## 7. Questions to expect

| Question | Answer |
|---|---|
| Where is the login? | Deliberately none. The server stores no user data, so there is nothing to protect. |
| Why SQLite? | Fine for a prototype. Set `DATABASE_URL` for Postgres; no code change. |
| The study says Celery + Redis. | APScheduler does the daily crawl without two extra services. `scheduler.py` explains why. |
| DistilBERT on 310 rows? | Small, so TF-IDF is the default and DistilBERT the comparison. Next: train on ~11k Act clauses labelled by source, validate on the hand-written rulebook as an independent test set. |
| How accurate is the obligation model? | No hand-checked number yet. Labels are heuristic, so its confidence is optimistic (it called "Mandatory DIR-3 KYC" informational). Next: hand-label ~100 sentences. That is why the UI shows it as a badge and never hides anything with it. |
| Is the data real? | Rows badged SAMPLE are fixtures; everything else was scraped. |
| Obligation vs relevance? | Obligation = does the text impose a duty on anyone (server). Relevance = does it apply to *you* (rule engine, browser, uses the private profile). |

---

## 8. Known gaps (say them before you are asked)

- Tiered PDF extraction (PyMuPDF / OCR) and the tender/recruitment relevance
  filter exist in the root `scrapers/` folder but are not yet wired into
  `backend/ingest.py`.
- MCA and CBIC scrapers have not been tested live.
- Email digests are built and tested but nothing is sent without SMTP
  credentials.
- Never deployed beyond localhost (a `docker-compose.yml` exists).
- `START_HERE.md` lists places where the technical study and the code
  disagree (the SHA-256 section especially). Read them before presenting.

---

## 9. If something breaks mid-demo

| Symptom | Fix |
|---|---|
| App shows no circulars | Backend running? Then **Check for updates**. |
| New rows not showing | Restart uvicorn, then **Check for updates**. |
| No badges on circulars | Rows stored before the obligation model existed: `python ingest.py --reclassify-all` (re-labels every row, deletes nothing), restart uvicorn, **Check for updates**. |
| `runner.py` very slow first time | Model loading; ~10 s, then fast. |
| Scraper returns 0 | `python diagnose_scraper.py <portal>`; fall back to sample rows. |
| Everything is wrong | `git stash; git checkout feature/transformers-v2-cleanup`, then section 5. |
