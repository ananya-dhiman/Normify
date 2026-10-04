# Archived scrapers (out of vertical scope)

These five scrapers work and are kept for reference, but they are deliberately
not in `SCRAPER_REGISTRY` and are never ingested.

| File | Portal | Why it is archived |
|---|---|---|
| `epf_scraper.py` | EPFO | Labour compliance, not a food-vertical regulator |
| `rbi_scraper.py` | RBI | Only relevant to regulated financial entities |
| `sebi_scraper.py` | SEBI | Only relevant to listed companies |
| `income_tax_scraper.py` | Income Tax | Direct tax, out of the narrowed scope |
| `rss_scraper.py` | Mixed RSS | Aggregator feed with no single issuing regulator |

## Why they were archived

The Activity 7 panel review asked for one thing specifically: stop scraping
broadly and shallowly across disconnected government portals, and build a
complete pipeline for a single vertical instead. Keeping nine scrapers
registered while claiming a narrowed scope would have contradicted that.

## Bringing one back

Reactivating a scraper is more than re-registering it. The rule engine matches
a circular to an obligation partly by regulator, and it applies a
cross-regulator veto: a circular from a portal it recognises will only match
rules whose `source_body` is that same regulator. So to bring one back:

1. Import it in `scrapers/__init__.py` and add it to `SCRAPER_REGISTRY`.
2. Add it to `ACTIVE_PORTALS` in `backend/ingest.py`.
3. Add rules for it in `backend/engine/rules.json` with the matching
   `source_body`, otherwise its circulars will be ingested and classified but
   will never generate a checklist item.
4. Add the portal to `KNOWN_REGULATORS` in
   `frontend/src/engine/ruleEngine.js`, or its circulars will be matched by
   keyword alone with no regulator check.
5. Widen the vertical claim in the technical study, or explain the exception.

Step 3 is the one that is easy to miss: without rules, a new scraper adds rows
to the policies feed and changes nothing a user sees.
