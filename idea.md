# Normify

AI-powered regulatory compliance tracker for Indian food-business startups — monitors government portals (FSSAI, GST), filters and classifies new circulars, and turns them into a personalized, deadline-driven compliance checklist.

## The problem

Indian startups answer to a dozen regulators (FSSAI, GST, MCA, RBI, SEBI, EPFO...), each publishing on its own portal with no unified feed, often as scanned or bilingual PDFs. Small businesses have no compliance team, so rule changes get missed until a penalty notice arrives. Existing RegTech tools are enterprise-priced and enterprise-shaped; nobody serves a 10-person food startup well.

## Scope

Deliberately narrowed from an initial 10-portal, generic-startup pitch to two portals — **FSSAI** (primary) and **GST** (secondary) — for one persona: an Indian food business. Two reasons: FSSAI is the harder extraction case (scanned, bilingual, broken PDF font maps), so hardening the pipeline against it generalizes to the other portals; and depth on the vertical that actually needs FSSAI beats shallow coverage of ten.

Two data streams feed the eventual checklist: **scraped circulars** (classified by whether they create an obligation, not by topic) and **self-generated deadlines** (e.g. FSSAI license renewal — computed instantly from data the user provides, no scraping or ML required).

## What I built

Diagnosed and fixed the data pipeline that everything downstream depends on:

- **Tiered PDF extraction** (PyMuPDF → pdfplumber → OCR fallback) with automatic quality scoring, replacing a single-library approach that was silently losing ~55% of scraped FSSAI documents to embedded-font corruption and scanned pages with no text layer
- **Rule-based relevance filter** distinguishing actual regulation from a portal's own internal business (procurement tenders, staff recruitment, press releases) — applied automatically at scrape time via a `RawUpdate` hook, so every future scrape is tagged with zero added wiring
- **Corpus deduplication fix**: FSSAI appends a rotating auth token to every PDF link, which was defeating URL-based dedup and inflating document counts 2–3x across repeated scrapes; rewrote the dedup key to use document title with a quality-based tiebreak
- **Measurement tooling** (`scripts/check_extraction.py`, `scripts/corpus.py`) that reports true corpus size and usability instead of assumed numbers — surfaced that the real bottleneck wasn't scraper coverage (as initially assumed) but a measurement bug undercounting valid PDF links

**Result:** corrected a corpus size estimate that was off by ~3x, and raised the measured usable-document rate from an assumed 13 documents to 12 of 15 real regulatory documents cleanly extracted (80%), before installing any new dependency.

## Architecture

- **Scrapers** (Python, Selenium/BeautifulSoup) — render JS-driven government portals, extract structured updates
- **NLP pipeline** (DistilBERT topic classifier — 9 categories — plus a second DistilBERT obligation classifier: obligation / informational — since topic is near-free from the source portal but "does this create an obligation" isn't. See `backend/pipeline/OBLIGATION_CLASSIFIER.md` for data source, weak-labeling method, and status.)
- **Urgency scoring** — deterministic keyword rules, not learned, so a compliance-critical judgment stays auditable
- **Frontend** (React) — registration wizard, dashboard, checklist, currently on mock data pending backend wiring

## Status

Working prototype, not production. Scrapers run against live portals; NLP pipeline and frontend are being wired to real data incrementally. No persistence layer yet (deliberate — added when the demo actually needs state to survive a session, not before).

## Next

- Install PyMuPDF/OCR dependencies to close the remaining extraction gap
- FSSAI company-profile schema + license-renewal deadline logic (self-generated compliance stream, independent of the scraping pipeline)
- Obligation classifier: hand-correct a sample of the weak-labeled training set to get a real accuracy number, tighten the `obligation_signals` heuristic in `backend/engine/rules.json` based on what that surfaces, and consider training on paragraph-length chunks to close the granularity gap with real circular-length inference inputs — see `backend/pipeline/OBLIGATION_CLASSIFIER.md`
