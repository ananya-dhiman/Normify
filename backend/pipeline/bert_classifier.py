"""
DistilBERT Policy Classifier — Stage 02 of Normify NLP Pipeline
-----------------------------------------------------------------
Fine-tunes distilbert-base-uncased on regulatory compliance categories.

Pipeline role:
  Stage 01: SHA-256 dedup      (pdf_store.py + manifest.json)
  Stage 02: NLP Classification → THIS FILE
  Stage 03: T5 Summarization   (summariser.py)
  Stage 04: Urgency Scoring    (urgency.py)

Training data:
  backend/pipeline/training_data_clean.json
  (10,295 samples, preprocessed by scripts/preprocess_training_data.py)

Labels (8 categories):
  tax_compliance, environmental, corporate_governance,
  data_privacy, labour_law, cybersecurity, anti_corruption,
  financial_reporting

Design decisions:
  - Weighted cross-entropy loss to handle ~10x class imbalance
    (financial_reporting: 305 samples vs tax_compliance: 3,047)
  - max_length=256 tokens (legal chunks are 90-150 words median;
    512 wastes memory/speed with no accuracy gain on this data)
  - Local model checkpoint preferred over Hub (offline-capable)
  - Confidence < 0.60 → flagged for admin review at inference time
"""

import json
import os
import sys
import torch
import numpy as np

# Fix for OpenMP duplicate library error on Windows
os.environ["KMP_DUPLICATE_LIB_OK"] = "True"

from pathlib import Path
from dataclasses import dataclass
from typing import Optional, List, Dict

from transformers import (
    DistilBertTokenizerFast,
    DistilBertForSequenceClassification,
    Trainer,
    TrainingArguments,
    pipeline as hf_pipeline,
    EarlyStoppingCallback,
)
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from sklearn.utils.class_weight import compute_class_weight

# ── Paths ──────────────────────────────────────────────────────────────────────
_BASE          = Path(__file__).parent
TRAINING_DATA  = _BASE / "training_data_clean.json"   # preprocessed
MODEL_DIR      = _BASE / "bert_model"                 # fine-tuned output
LOCAL_BASE_DIR = _BASE / "models" / "distilbert-base-uncased"  # pre-downloaded
HUB_MODEL_NAME = "distilbert-base-uncased"

# Confidence threshold below which a prediction is flagged for admin review
LOW_CONFIDENCE_THRESHOLD = 0.60


def _base_model_path() -> str:
    """Prefer locally downloaded checkpoint; fall back to Hub."""
    if LOCAL_BASE_DIR.exists() and (LOCAL_BASE_DIR / "config.json").exists():
        return str(LOCAL_BASE_DIR)
    return HUB_MODEL_NAME


# ── Category definitions ───────────────────────────────────────────────────────
# Order matters: index = label_id in the fine-tuned model
CATEGORIES = [
    "tax_compliance",
    "environmental",
    "corporate_governance",
    "data_privacy",
    "labour_law",
    "cybersecurity",
    "anti_corruption",
    "financial_reporting",
]

LABEL2ID: Dict[str, int] = {cat: i for i, cat in enumerate(CATEGORIES)}
ID2LABEL: Dict[int, str] = {i: cat for i, cat in enumerate(CATEGORIES)}

CATEGORY_LABELS: Dict[str, str] = {
    "tax_compliance":       "Tax & GST Compliance",
    "environmental":        "Environmental / Food Safety",
    "corporate_governance": "Corporate Governance",
    "data_privacy":         "Data Privacy & Protection",
    "labour_law":           "Labour & Employment Law",
    "cybersecurity":        "Cybersecurity & IT Compliance",
    "anti_corruption":      "Anti-Corruption & AML",
    "financial_reporting":  "Financial Reporting & Disclosure",
}

NUM_LABELS = len(CATEGORIES)


# ── Dataset wrapper ────────────────────────────────────────────────────────────

class PolicyDataset(torch.utils.data.Dataset):
    def __init__(self, encodings, labels):
        self.encodings = encodings
        self.labels = labels

    def __getitem__(self, idx):
        item = {k: torch.tensor(v[idx]) for k, v in self.encodings.items()}
        item["labels"] = torch.tensor(self.labels[idx])
        return item

    def __len__(self):
        return len(self.labels)


# ── Weighted-loss Trainer ──────────────────────────────────────────────────────

class WeightedTrainer(Trainer):
    """
    Hugging Face Trainer subclass that applies per-class weights to the
    cross-entropy loss.  Prevents the majority class (tax_compliance, ~30%)
    from dominating at the expense of financial_reporting (~3%).
    """

    def __init__(self, *args, class_weights: Optional[torch.Tensor] = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.class_weights = class_weights  # shape: (num_labels,)

    def compute_loss(self, model, inputs, return_outputs=False, **kwargs):
        labels = inputs.pop("labels")
        outputs = model(**inputs)
        logits = outputs.logits

        if self.class_weights is not None:
            weights = self.class_weights.to(logits.device)
            loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
        else:
            loss_fn = torch.nn.CrossEntropyLoss()

        loss = loss_fn(logits, labels)
        return (loss, outputs) if return_outputs else loss


# ── Metrics ────────────────────────────────────────────────────────────────────

def compute_metrics(pred):
    labels = pred.label_ids
    preds = pred.predictions.argmax(-1)
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, preds, average="weighted", zero_division=0
    )
    acc = accuracy_score(labels, preds)
    return {"accuracy": round(acc, 4), "f1": round(f1, 4),
            "precision": round(precision, 4), "recall": round(recall, 4)}


# ── Training ───────────────────────────────────────────────────────────────────

def train(epochs: int = 3, batch_size: int = None, verbose: bool = True) -> None:
    """
    Fine-tune DistilBERT on training_data_clean.json.

    Auto-detects GPU vs CPU and adjusts settings accordingly:
      GPU (CUDA):  batch=32, fp16=True  → ~6-10 min  on RTX 3050 Ti
      CPU (16c):   batch=16, fp16=False → ~1.5-2 hrs
    """
    use_gpu = torch.cuda.is_available()
    if batch_size is None:
        batch_size = 32 if use_gpu else 16
    if verbose:
        device_name = torch.cuda.get_device_name(0) if use_gpu else "CPU"
        print(f"[BERT] Device: {device_name}  |  batch_size={batch_size}  |  fp16={use_gpu}")
    if not TRAINING_DATA.exists():
        raise FileNotFoundError(
            f"Training data not found: {TRAINING_DATA}\n"
            "Run: python scripts/preprocess_training_data.py"
        )

    if verbose:
        print(f"\n[BERT] Loading training data: {TRAINING_DATA.name}")

    with open(TRAINING_DATA, encoding="utf-8") as f:
        data = json.load(f)

    # Filter to known labels only (safety guard)
    data = [d for d in data if d.get("label") in LABEL2ID]

    texts  = [d["text"] for d in data]
    labels = [LABEL2ID[d["label"]] for d in data]

    if verbose:
        from collections import Counter
        counts = Counter(d["label"] for d in data)
        print(f"[BERT] Samples: {len(data):,}  Labels: {len(counts)}")
        for lbl, cnt in sorted(counts.items(), key=lambda x: -x[1]):
            print(f"       {lbl:<30s} {cnt:>5,}")

    # ── Class weights (inverse frequency) ─────────────────────────────────
    unique_labels = sorted(set(labels))
    class_weights_np = compute_class_weight(
        class_weight="balanced", classes=np.array(unique_labels), y=np.array(labels)
    )
    class_weights = torch.tensor(class_weights_np, dtype=torch.float)
    if verbose:
        print(f"\n[BERT] Class weights (balanced):")
        for idx, w in zip(unique_labels, class_weights_np):
            print(f"       {ID2LABEL[idx]:<30s} {w:.3f}")

    # ── Train / val split ──────────────────────────────────────────────────
    train_texts, val_texts, train_labels, val_labels = train_test_split(
        texts, labels, test_size=0.15, random_state=42, stratify=labels
    )
    if verbose:
        print(f"\n[BERT] Train: {len(train_texts):,}  Val: {len(val_texts):,}")

    # ── Tokenize ───────────────────────────────────────────────────────────
    base = _base_model_path()
    if verbose:
        print(f"[BERT] Loading tokenizer from: {base}")
    tokenizer = DistilBertTokenizerFast.from_pretrained(base)

    train_enc = tokenizer(train_texts, truncation=True, padding=True, max_length=256)
    val_enc   = tokenizer(val_texts,   truncation=True, padding=True, max_length=256)

    train_dataset = PolicyDataset(train_enc, train_labels)
    val_dataset   = PolicyDataset(val_enc,   val_labels)

    # ── Model ──────────────────────────────────────────────────────────────
    # Always load from Hub name or local weights — NOT from a previously
    # fine-tuned checkpoint that might have a different num_labels.
    # The classification head (pre_classifier + classifier) is always
    # freshly initialised because num_labels changed (9 → 8).
    if verbose:
        print(f"[BERT] Loading base model from: {base}")
    model = DistilBertForSequenceClassification.from_pretrained(
        base,
        num_labels=NUM_LABELS,
        id2label=ID2LABEL,
        label2id=LABEL2ID,
        ignore_mismatched_sizes=True,
    )

    # ── Training arguments ─────────────────────────────────────────────────
    warmup_steps = max(50, (len(train_dataset) // batch_size) // 10)
    training_args = TrainingArguments(
        output_dir=str(_BASE / "results"),
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size * 2,
        learning_rate=3e-5,
        warmup_steps=warmup_steps,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="f1",
        greater_is_better=True,
        logging_steps=25,
        report_to="none",
        dataloader_num_workers=0,   # 0 = safe on Windows for both CPU and GPU
        fp16=use_gpu,               # True on CUDA, False on CPU
        bf16=False,
        save_total_limit=1,
    )

    trainer = WeightedTrainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        compute_metrics=compute_metrics,
        class_weights=class_weights,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)],
    )

    if verbose:
        steps_per_epoch = len(train_dataset) // batch_size
        total_steps = steps_per_epoch * epochs
        secs_per_step = 0.25 if use_gpu else 4.0
        est_min = int(total_steps * secs_per_step / 60)
        device_tag = "GPU (fp16)" if use_gpu else "CPU"
        print(f"\n[BERT] Starting fine-tuning: {epochs} epochs | batch={batch_size} | {device_tag}")
        print(f"[BERT] ~{total_steps:,} steps — estimated {est_min}-{est_min*2} min\n")

    trainer.train()

    if verbose:
        print(f"\n[BERT] Saving fine-tuned model to: {MODEL_DIR}")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(MODEL_DIR))
    tokenizer.save_pretrained(str(MODEL_DIR))

    if verbose:
        print(f"[BERT] Fine-tuning complete. Model saved to: {MODEL_DIR}")


# ── Inference ──────────────────────────────────────────────────────────────────

_INFERENCE_PIPELINE = None


def _get_pipeline():
    global _INFERENCE_PIPELINE
    if _INFERENCE_PIPELINE is None:
        if not MODEL_DIR.exists():
            print("[BERT] No fine-tuned model found. Training now...")
            train(epochs=3, verbose=True)
        _INFERENCE_PIPELINE = hf_pipeline(
            "text-classification",
            model=str(MODEL_DIR),
            tokenizer=str(MODEL_DIR),
            top_k=None,          # return scores for all labels
        )
    return _INFERENCE_PIPELINE


@dataclass
class ClassificationResult:
    category_id:       str
    category_label:    str
    confidence:        float
    matched_keywords:  List[str]
    needs_review:      bool        # True if confidence < LOW_CONFIDENCE_THRESHOLD


def classify(text: str) -> Optional[ClassificationResult]:
    """
    Classify a regulatory text into one of the 8 compliance categories.
    Returns None on error.

    If confidence < 0.60, needs_review=True is set — the caller should flag
    this for admin review instead of acting on it automatically.
    """
    pipe = _get_pipeline()
    try:
        all_scores = pipe(text[:512])       # returns list of {label, score}
        if not all_scores:
            return None
        # all_scores is list-of-list when top_k=None
        scores = all_scores[0] if isinstance(all_scores[0], list) else all_scores
        best = max(scores, key=lambda x: x["score"])
        category_id = best["label"]
        confidence  = round(best["score"], 4)
    except Exception as e:
        print(f"[BERT] classify() error: {e}")
        return None

    return ClassificationResult(
        category_id=category_id,
        category_label=CATEGORY_LABELS.get(category_id, category_id),
        confidence=confidence,
        matched_keywords=[],
        needs_review=(confidence < LOW_CONFIDENCE_THRESHOLD),
    )


# ── Entrypoint: run directly to retrain ───────────────────────────────────────

if __name__ == "__main__":
    import shutil
    if MODEL_DIR.exists():
        shutil.rmtree(MODEL_DIR)
        print(f"[BERT] Removed old model at {MODEL_DIR}")
    train(epochs=3, verbose=True)
