# Obligation classifier — handoff notes

What this is, where things live, and what's left. Written for whoever picks up
the DistilBERT training/tuning from here.

## What it does

Answers a different question than `bert_classifier.py` (which sorts a circular
by *topic* — tax, labour, privacy, etc.). This one answers: **does this text
create a compliance obligation for a business, or is it definitional /
procedural / administrative?** Binary: `obligation` vs `informational`.

That's the actual differentiator `idea.md` calls out — topic is near-free
from the source portal, "does this create an obligation" isn't.

No `draft` class. The original idea was a 3-class required/informational/draft
scheme, but the only real (non-placeholder) data available is full enacted
Act text (FSSAI, GST, MCA bare law) — there's no consultation/draft language
anywhere in an enacted statute, so `draft` had zero real examples to learn
from. Dropped it rather than fake it.

## Where things are

| File | Purpose |
|---|---|
| `backend/engine/rules.json` → `obligation_signals` | Keyword heuristic (definitional-phrases checked first, then obligation-phrases) — **only used to weak-label training data**, not shipped as the runtime classifier. |
| `scripts/weak_label_obligation.py` | Reads `data/Data_Fssai.json`, `Data_GST.json`, `Data_MCA.json`, keeps `quality: "good"` pages, splits into sentence-level clauses, applies the heuristic, balances the two classes, writes `backend/pipeline/obligation_training_data.json`. Re-run this if you change the heuristic or want a different sample size (`PER_CLASS_CAP`, currently 1500/class → 3000 total). |
| `backend/pipeline/obligation_training_data.json` | Weak-labeled training set, `[{text, label}]`. Tracked in git (same as `training_data.json` for the topic model). |
| `backend/pipeline/obligation_classifier.py` | Fine-tunes DistilBERT — mirrors `bert_classifier.py`'s structure 1:1 (`PolicyDataset`, `compute_metrics`, `train()`, singleton-pipeline `classify()`). Saves to `backend/pipeline/obligation_model/` (gitignored, same as `bert_model/`). Run directly (`python backend/pipeline/obligation_classifier.py`) to force a retrain. |
| `backend/pipeline/run_pipeline.py` | Wired in: runs `classify_obligation()` per policy alongside the topic classifier, adds `obligation` + `obligation_confidence` to each result. |
| `backend/models.py` / `backend/schemas.py` | `obligation` + `obligation_confidence` columns/fields added, matching the existing `category`/`urgency` pattern. `api/policies.py` is still an in-memory stub (no DB wiring yet, per `idea.md`) — not touched. |

## Status as of tonight

Weak-labeling ran clean: 4,915 raw `obligation` / 6,439 raw `informational`
candidates from the three Acts, capped/balanced to 1,500 each (3,000 total,
already committed as `obligation_training_data.json`).

**Training has NOT been run to completion anywhere** — it was test-run on
this machine to confirm the code path works end-to-end (confirmed clean
through ~28% of epoch 1, ~2.3-2.6s/step on a 12-core CPU, no GPU — so budget
roughly 20-25 min for 600 steps / 2 epochs on similar hardware), then
deliberately stopped since training is happening on a different machine.
No partial checkpoint was written (checkpoints save at end-of-epoch, and it
was stopped mid-epoch-1), so there's nothing stale to clean up —
`backend/pipeline/obligation_model/` doesn't exist yet.

To train: `python backend/pipeline/obligation_classifier.py` from the repo
root (needs the same venv deps: `transformers`, `torch`, `accelerate>=1.1.0`,
`scikit-learn`). Or just run `run_pipeline.py` — it auto-trains on first run
if `obligation_model/` doesn't exist yet, same as it already does for the
topic classifier.

Two environment fixes were needed and are already applied — not obligation-specific,
they'd have hit the topic classifier too:
- `transformers==5.16.1` in this venv dropped the `logging_dir` kwarg from
  `TrainingArguments` — removed from both `obligation_classifier.py` and
  `bert_classifier.py`.
- `accelerate` wasn't installed — installed (`accelerate>=1.1.0`, needed by
  `Trainer`). Not yet added to `requirements.txt` — worth doing.

## Known caveats (say these in the demo, don't hide them)

- **Weak-labeled, not hand-corrected.** Labels come from keyword heuristics
  applied to real Act text, not human review. Accurate framing: "weak-labeled
  from real FSSAI/GST/MCA statute text via legal-phrasing heuristics,
  hand-correction is next" — this is literally `idea.md`'s own stated
  trajectory for the topic model too, so it's a consistent story.
- **Granularity mismatch.** Training examples are single sentences pulled out
  of Act text; `run_pipeline.py` runs the classifier on full paragraph-length
  circulars (`dummy_policies.json`). The signal (presence of "shall/mandatory/
  penalty"-type language) should still transfer, but don't expect
  sentence-classifier-level precision on paragraph inputs without further
  tuning.
- Some heuristic noise got into the training set on inspection (e.g. a lab
  test procedure sentence — "shall produce a copious precipitate" — got
  tagged `obligation` because of the bare "shall", when it's actually a food
  additive testing method, not a business duty). The heuristic in
  `rules.json`'s `obligation_signals` is the first thing to refine.

## Natural next steps

- Hand-correct a sample (50-100 examples/class) from
  `obligation_training_data.json` and compare against the model's own
  predictions to get a real accuracy number — `backend/pipeline/model_stats.py`
  is the existing eval pattern for the topic classifier; the same approach
  (load model, run inference over labeled data, `classification_report`)
  applies directly if you swap in `obligation_classifier`'s `MODEL_DIR` /
  `TRAINING_DATA`.
- Tighten the `obligation_signals` heuristic based on what hand-correction
  surfaces (the lab-test false positive above is a good starting example).
- Consider training on paragraph-length chunks instead of single sentences to
  close the granularity gap with real inference inputs.
