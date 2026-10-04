# Normify

Regulatory compliance automation for Indian FMCG food businesses. Monitors
MCA, GST/CBIC and FSSAI, classifies what they publish, and generates a
personalised compliance checklist with due dates.

The distinguishing property is architectural: **the server never receives the
user's company data.** Company name, CIN, GSTIN, turnover and headcount live
in IndexedDB on the user's own device. The server holds public government
circulars and a public rulebook. Personalisation happens in the browser.

---

## Running it

Two processes. Neither needs credentials to get started.

### Backend

```bash
cd backend
pip install -r requirements.txt        # see the note on torch below
python ingest.py --seed                # load the dev fixture into SQLite
uvicorn main:app --reload --port 8000
```

API docs at <http://localhost:8000/docs>.

`torch` and `transformers` are about 2 GB. You can skip that block in
`requirements.txt`: the ingestion pipeline falls back to the rulebook-keyword
classifier and an extractive summariser, prints a warning saying so, and the
app still works end to end.

### Frontend

```bash
cd frontend
npm install
npm run dev                            # http://localhost:5173
```

Set `VITE_API_URL` if the backend is not on `localhost:8000`.

### Scraping real circulars

```bash
cd backend
python ingest.py --portal fssai --limit 20
python ingest.py --portal all --limit 10     # mca, gst, cbic, fssai
python ingest.py --stats                     # what is in the database
python ingest.py --seed --reclassify         # refresh derived fields after
                                             # editing rules.json
```

The `gst` scraper needs Selenium and a Chrome driver because the GST portal
renders its tables client-side. If Selenium is not installed that one scraper
is skipped rather than breaking everything; `GET /health` reports which
scrapers loaded.

### Tests

```bash
cd frontend
npm test          # 68 unit checks: rule engine, due dates, privacy boundary
npm run test:e2e  # 22 browser checks, needs both servers running
```

---

## How it fits together

```
Government portals
       |
       v
  scrapers/          per-portal, inheriting BaseScraper
       |
       v
  ingest.py          identify -> classify -> score urgency -> summarise -> persist
       |
       v
  SQLite/Postgres    policies + categories. No user tables.
       |
       v
  FastAPI            GET /policies, GET /rules, POST /summarise
       |
       |  public data only, identical for every user
       v
  ================ the privacy boundary ================
       |
       v
  IndexedDB          profile, checklist, cached policies   [on the device]
       |
       v
  ruleEngine.js      matches the rulebook against the profile, in the browser
       |
       v
  React UI           dashboard, checklist, profile
```

### The two things worth understanding

**The rulebook** (`backend/engine/rules.json`) is the domain knowledge: 27
obligations across MCA, CBIC and FSSAI, each with keywords, the entity types
and profile conditions it applies to, statutory due-date logic, a citation and
the penalty for missing it. It is public data with no user information, so it
is served openly and cached by the client.

**The rule engine** (`frontend/src/engine/ruleEngine.js`) runs in the browser.
It makes no network calls: the caller hands it the profile, the policies and
the rulebook as plain data, so it is structurally incapable of transmitting
the profile. It generates two kinds of item:

- *statutory calendar* items, which apply because of who you are (GSTR-3B is
  due on the 20th whether or not CBIC published anything this week), and
- *circular-triggered* items, which apply because a specific circular matched
  a rule, and which carry that circular as their citable source.

Because the profile stores turnover and headcount as ranges rather than exact
figures, a range can straddle a statutory threshold. The engine resolves that
in favour of surfacing the obligation and flags it `threshold_uncertain`, so
the UI says "applies if your turnover exceeds Rs 5 crore" rather than silently
dropping a filing you may owe. For a compliance tool a false positive costs a
glance and a false negative costs a penalty.

---

## The privacy boundary

Enforced in `frontend/src/api/privacy.js` by two independent mechanisms:

1. **Construction.** `projectProfile` builds the outbound object by copying an
   explicit allowlist: entity type, sector, state, headcount band, and the GST
   / FSSAI / import flags. Any field added to the profile later is excluded by
   default.
2. **Verification.** `assertNoIdentifiers` re-reads the finished payload and
   throws before any `fetch` if it finds the profile's own identifying values,
   or an identifier-shaped string in text Normify generated.

The second exists because the first is only as good as the allowlist. If
someone widens it, or interpolates a field straight into a prompt, the request
fails loudly at the call site instead of quietly succeeding in production.

`POST /summarise` enforces the same property server-side: the Pydantic schema
sets `extra="forbid"`, so a client cannot attach a `user_id` or a profile
object, and the endpoint rejects prompts containing identifier-shaped strings.
A server that trusts its client for a privacy property does not have that
property.

The UI exposes this rather than asserting it. Every checklist item has a **Show
exactly what gets sent** control that prints the literal outbound payload
beside the list of withheld fields.

### There is no authentication, deliberately

No login page, no password, no JWT, no session, no `users` table. The server
stores no per-user data, so there is nothing for an auth layer to protect. The
protected routes gate on whether a profile exists in IndexedDB. A full
compromise of the server exposes public government circulars.

Consequences worth being honest about: clearing browser data is a real reset,
and moving devices needs the export/import flow on the profile page.

---

## Data provenance

Every policy row carries `provenance`:

- `scraped` — fetched from a government portal.
- `fixture` — from `backend/pipeline/dev_fixture_food.json`, representative
  development data so the engine and UI can be exercised without network
  access to the portals. Badged **sample** everywhere it appears in the UI.

The regulatory instruments the fixture references are real. The circular
numbers, dates and wording are illustrative. Run a real crawl before any
demo where the data itself is the point.

---

## Layout

```
backend/
  main.py              FastAPI app
  db.py                engine and session; SQLite by default
  models.py            policies, categories, email_subscriptions
  ingest.py            scrapers -> pipeline -> database
  engine/rules.json    the compliance rulebook (27 rules)
  api/                 policies, rules, summarise, subscribe
  pipeline/            classifier, summariser, urgency, deduplicator
  scrapers/            mca, gst, cbic, fssai  (+ archive/)
frontend/src/
  database/localDb.js  Dexie schema and helpers
  engine/              ruleEngine.js, dueDates.js  (+ tests)
  api/                 privacy.js, llmService.js, client.js  (+ tests)
  services/sync.js     fetch public data, then re-run the engine
  hooks/               useLocalCompliance
  pages/               Landing, Register (onboarding), Dashboard, Checklist, Profile
  _removed/            LoginPage, with a note on why
_archive/              the retired Flask harness and duplicated scrapers
```

---

## Known gaps

- **The DistilBERT classifier has no `food_safety` label.** Its nine
  categories are the pre-narrowing set, so FSSAI circulars classify poorly.
  `rules.json` now defines the category and the keyword fallback uses it
  correctly, but the transformer needs retraining. The rule engine matches on
  keywords and regulator rather than on the classifier's category, so this
  degrades summary quality rather than breaking the checklist.
- **No scheduler.** `ingest.py` is run manually. The technical study describes
  Celery and Redis; neither is wired up.
- **Email digests are not sent.** `POST /subscribe` persists the opt-in;
  nothing dispatches.
- **The web font loads from Google Fonts,** which an offline-first app
  arguably should not depend on. There is a full system-font fallback, so a
  blocked request costs appearance only.
