"""
DistilBERT Policy Classifier
-----------------------------
Replaces the TF-IDF + Logistic Regression baseline.
Uses Hugging Face Transformers to fine-tune DistilBERT on regulatory categories.

Stage 02 (Eval 2 — Transformer) as specified in Normify NLP design doc.
"""

import json
import os
import torch
import numpy as np

# Fix for OpenMP duplicate library error on Windows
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
TRAINING_DATA = _BASE / "training_data.json"
MODEL_DIR     = _BASE / "bert_model"

# ── Category metadata (id → human label) ──────────────────────────────────────
CATEGORIES = [
    "data_privacy", "financial_reporting", "environmental", 
    "labour_law", "corporate_governance", "tax_compliance", 
    "cybersecurity", "anti_corruption", "unclassified"
]

LABEL2ID = {cat: i for i, cat in enumerate(CATEGORIES)}
ID2LABEL = {i: cat for i, cat in enumerate(CATEGORIES)}

# Human-friendly labels for UI
CATEGORY_LABELS: Dict[str, str] = {
    "data_privacy":         "Data Privacy & Protection",
    "financial_reporting":  "Financial Reporting & Disclosure",
    "environmental":        "Environmental Compliance",
    "labour_law":           "Labour & Employment Law",
    "corporate_governance": "Corporate Governance",
    "tax_compliance":       "Tax & GST Compliance",
    "cybersecurity":        "Cybersecurity & IT Compliance",
    "anti_corruption":      "Anti-Corruption & AML",
    "unclassified":         "General / Unclassified"
}


@dataclass
class ClassificationResult:
    category_id:      str
    category_label:   str
    confidence:       float
    matched_keywords: List[str]

class PolicyDataset(torch.utils.data.Dataset):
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

def train(epochs: int = 3, batch_size: int = 8, verbose: bool = True):
    """
    Fine-tune DistilBERT on the training data.
    """
    if verbose:
        print(f"\n[BERT] Loading training data from {TRAINING_DATA}...")
    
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

    train_dataset = PolicyDataset(train_encodings, train_labels)
    val_dataset = PolicyDataset(val_encodings, val_labels)

    model = DistilBertForSequenceClassification.from_pretrained(
        'distilbert-base-uncased', 
        num_labels=len(CATEGORIES),
        id2label=ID2LABEL,
        label2id=LABEL2ID
    )

    training_args = TrainingArguments(
        output_dir=str(_BASE / "results"),
        num_train_epochs=2,         # Aggressively reduced epochs
        learning_rate=2e-5,         # Lower learning rate for stability
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        warmup_steps=100,
        weight_decay=0.1,           # Strong regularization
        logging_dir=str(_BASE / "logs"),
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
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)] # Stop if no improvement
    )

    if verbose:
        print(f"[BERT] Starting training for {epochs} epochs...")
    
    trainer.train()
    
    if verbose:
        print(f"[BERT] Saving model to {MODEL_DIR}...")
    
    trainer.save_model(str(MODEL_DIR))
    tokenizer.save_pretrained(str(MODEL_DIR))

# Singleton for inference
_INFERENCE_PIPELINE = None

def _get_pipeline():
    global _INFERENCE_PIPELINE
    if _INFERENCE_PIPELINE is None:
        if not MODEL_DIR.exists():
            print("[BERT] No model found. Training now (this might take a few minutes)...")
            train(epochs=3, verbose=True)
        
        _INFERENCE_PIPELINE = pipeline(
            "text-classification", 
            model=str(MODEL_DIR), 
            tokenizer=str(MODEL_DIR)
        )
    return _INFERENCE_PIPELINE

def classify(text: str) -> Optional[ClassificationResult]:
    """
    Classify a policy text using the fine-tuned DistilBERT model.
    """
    pipe = _get_pipeline()
    # By default, it returns the top result: [{'label': '...', 'score': ...}]
    results = pipe(text[:512])
    
    if not results:
        return None
        
    best_match = results[0]
    category_id = best_match['label']
    confidence = best_match['score']

    return ClassificationResult(
        category_id=category_id,
        category_label=CATEGORY_LABELS.get(category_id, category_id),
        confidence=round(confidence, 4),
        matched_keywords=[]
    )

if __name__ == "__main__":
    # Force retrain when run directly
    import shutil
    if MODEL_DIR.exists():
        shutil.rmtree(MODEL_DIR)
    train(epochs=5, verbose=True)
