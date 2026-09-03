"""
DistilBERT Obligation Classifier
---------------------------------
Answers "does this text create a compliance obligation for a business",
as opposed to bert_classifier.py's topic classification.

Fine-tuned on weak-labeled clauses from real FSSAI/GST/MCA Act text
(see scripts/weak_label_obligation.py) rather than hand-labeled data.
"""

import json
import os
import torch

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, List, Dict
from transformers import (
    DistilBertTokenizer,
    DistilBertForSequenceClassification,
    Trainer,
    TrainingArguments,
    pipeline
)
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_recall_fscore_support

# ── Paths ─────────────────────────────────────────────────────────────────────
_BASE         = Path(__file__).parent
TRAINING_DATA = _BASE / "obligation_training_data.json"
MODEL_DIR     = _BASE / "obligation_model"

# ── Category metadata ───────────────────────────────────────────────────────
CATEGORIES = ["obligation", "informational"]

LABEL2ID = {cat: i for i, cat in enumerate(CATEGORIES)}
ID2LABEL = {i: cat for i, cat in enumerate(CATEGORIES)}

CATEGORY_LABELS: Dict[str, str] = {
    "obligation":    "Creates Obligation",
    "informational": "Informational / Definitional",
}


@dataclass
class ObligationResult:
    label:      str
    label_text: str
    confidence: float


class ObligationDataset(torch.utils.data.Dataset):
    def __init__(self, encodings, labels):
        self.encodings = encodings
        self.labels = labels

    def __getitem__(self, idx):
        item = {key: torch.tensor(val[idx]) for key, val in self.encodings.items()}
        item['labels'] = torch.tensor(self.labels[idx])
        return item

    def __len__(self):
        return len(self.labels)


def compute_metrics(pred):
    labels = pred.label_ids
    preds = pred.predictions.argmax(-1)
    precision, recall, f1, _ = precision_recall_fscore_support(labels, preds, average='weighted')
    acc = accuracy_score(labels, preds)
    return {
        'accuracy': acc,
        'f1': f1,
        'precision': precision,
        'recall': recall
    }


def train(epochs: int = 2, batch_size: int = 8, verbose: bool = True):
    """
    Fine-tune DistilBERT on the weak-labeled obligation training data.
    """
    if verbose:
        print(f"\n[OBLIGATION] Loading training data from {TRAINING_DATA}...")

    with open(TRAINING_DATA, encoding="utf-8") as f:
        data = json.load(f)

    texts = [d["text"] for d in data]
    labels = [LABEL2ID[d["label"]] for d in data]

    train_texts, val_texts, train_labels, val_labels = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )

    tokenizer = DistilBertTokenizer.from_pretrained('distilbert-base-uncased')

    train_encodings = tokenizer(train_texts, truncation=True, padding=True, max_length=128)
    val_encodings = tokenizer(val_texts, truncation=True, padding=True, max_length=128)

    train_dataset = ObligationDataset(train_encodings, train_labels)
    val_dataset = ObligationDataset(val_encodings, val_labels)

    model = DistilBertForSequenceClassification.from_pretrained(
        'distilbert-base-uncased',
        num_labels=len(CATEGORIES),
        id2label=ID2LABEL,
        label2id=LABEL2ID
    )

    training_args = TrainingArguments(
        output_dir=str(_BASE / "obligation_results"),
        num_train_epochs=epochs,
        learning_rate=2e-5,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        warmup_steps=100,
        weight_decay=0.1,
        logging_steps=10,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="f1",
    )

    from transformers import EarlyStoppingCallback

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        compute_metrics=compute_metrics,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)]
    )

    if verbose:
        print(f"[OBLIGATION] Starting training for {epochs} epochs...")

    trainer.train()

    if verbose:
        print(f"[OBLIGATION] Saving model to {MODEL_DIR}...")

    trainer.save_model(str(MODEL_DIR))
    tokenizer.save_pretrained(str(MODEL_DIR))


# Singleton for inference
_INFERENCE_PIPELINE = None


def _get_pipeline():
    global _INFERENCE_PIPELINE
    if _INFERENCE_PIPELINE is None:
        if not MODEL_DIR.exists():
            print("[OBLIGATION] No model found. Training now (this might take a while)...")
            train(epochs=2, verbose=True)

        _INFERENCE_PIPELINE = pipeline(
            "text-classification",
            model=str(MODEL_DIR),
            tokenizer=str(MODEL_DIR)
        )
    return _INFERENCE_PIPELINE


def classify(text: str) -> Optional[ObligationResult]:
    """
    Classify whether a policy text creates a compliance obligation.
    """
    pipe = _get_pipeline()
    results = pipe(text[:512])

    if not results:
        return None

    best_match = results[0]
    label = best_match['label']
    confidence = best_match['score']

    return ObligationResult(
        label=label,
        label_text=CATEGORY_LABELS.get(label, label),
        confidence=round(confidence, 4),
    )


if __name__ == "__main__":
    import shutil
    if MODEL_DIR.exists():
        shutil.rmtree(MODEL_DIR)
    train(epochs=2, verbose=True)
