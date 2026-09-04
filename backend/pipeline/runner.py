"""
Normify Model Runner — DistilBERT Classifier & T5 Summarizer Evaluation
-------------------------------------------------------------------------
Runner script to demonstrate:
  1. DistilBERT sequence classifier stats & live test evals
  2. T5-small abstractive text summarizer test outputs
  3. Model performance evaluation metrics

Usage:
    python backend/pipeline/runner.py
"""

import os
import sys
import time
import json
import torch
from pathlib import Path

# Fix OpenMP issue on Windows
os.environ["KMP_DUPLICATE_LIB_OK"] = "True"

# Add backend directory to sys.path
_PIPELINE_DIR = Path(__file__).parent
_BACKEND_DIR = _PIPELINE_DIR.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from pipeline.bert_classifier import (
    MODEL_DIR,
    CATEGORIES,
    CATEGORY_LABELS,
    classify,
    LOW_CONFIDENCE_THRESHOLD,
)
from pipeline.summariser import t5_summarise, summarise


# Sample regulatory policy text snippets for live evaluation
SAMPLE_TEST_CASES = [
    {
        "title": "GST Invoice & Input Tax Credit Amendment",
        "text": (
            "All registered taxpayers under GST must file Form GSTR-3B by the 20th of every month. "
            "Failure to claim Input Tax Credit (ITC) within the stipulated timeframe of section 16(4) "
            "shall lead to forfeiture of tax credits. Tax invoicing details must match the e-way bill portal."
        ),
        "expected": "tax_compliance"
    },
    {
        "title": "Data Protection & Privacy Notice",
        "text": (
            "Data fiduciaries must implement appropriate technical and organizational measures to safeguard "
            "personal data against unauthorized access, breach, processing, or destruction. Any data breach "
            "must be reported to the Data Protection Board within 6 hours of discovery."
        ),
        "expected": "data_privacy"
    },
    {
        "title": "FSSAI Food Packaging & Safety Norms",
        "text": (
            "Food Business Operators (FBOs) are required to ensure clear labeling of nutritional content, "
            "allergen declarations, and manufacturing dates on all packaged food products. Recycling plastics "
            "in direct contact with food is strictly prohibited under environmental and safety guidelines."
        ),
        "expected": "environmental"
    },
    {
        "title": "Corporate Board Diversity & Audit Committee Rules",
        "text": (
            "Every listed company shall ensure that its Board of Directors has an optimum combination of executive "
            "and non-executive directors with at least one independent woman director. The Audit Committee must meet "
            "at least four times a year with a minimum quorum of two independent members."
        ),
        "expected": "corporate_governance"
    }
]


def print_banner(title: str):
    print("\n" + "=" * 75)
    print(f"  {title}")
    print("=" * 75)


def run_distilbert_evaluation():
    print_banner("1. DISTILBERT CLASSIFIER STATS & EVALUATION")

    print(f"  Model Path            : {MODEL_DIR.resolve()}")
    model_exists = MODEL_DIR.exists()
    print(f"  Model Checkpoint Status: {'[AVAILABLE]' if model_exists else '[NOT FOUND - RUN TRAINING]'}")
    print(f"  Supported Categories  : {len(CATEGORIES)}")
    for cat in CATEGORIES:
        print(f"    - {cat:<24} ({CATEGORY_LABELS.get(cat, cat)})")
    
    if model_exists:
        # Calculate parameter count if model PyTorch file exists
        model_file = MODEL_DIR / "model.safetensors"
        if model_file.exists():
            size_mb = model_file.stat().st_size / (1024 * 1024)
            print(f"  Model File Size       : {size_mb:.2f} MB")

    print("\n  --- Live Inference Tests on Regulatory Samples ---")

    for i, test in enumerate(SAMPLE_TEST_CASES, 1):
        print(f"\n  [Sample {i}] {test['title']}")
        print(f"  Text Snippet  : {test['text'][:100]}...")
        
        start_time = time.time()
        result = classify(test["text"])
        infer_time_ms = (time.time() - start_time) * 1000

        if result:
            review_flag = " [NEEDS REVIEW]" if result.needs_review else " [CONFIDENT]"
            print(f"  Predicted Cat : {result.category_label} ({result.category_id})")
            print(f"  Confidence    : {result.confidence * 100:.2f}%{review_flag}")
            print(f"  Inference Time: {infer_time_ms:.1f} ms")
        else:
            print("  Prediction    : Failed / Model loading error")


def run_t5_evaluations():
    print_banner("2. T5-SMALL ABSTRACTIVE SUMMARIZER TEST OUTPUTS")

    print("  Model Architecture: T5 (Text-to-Text Transfer Transformer - t5-small)")
    print("  Task Prefix       : 'summarize: '")
    print("  Running inference on sample regulatory documents...\n")

    for i, test in enumerate(SAMPLE_TEST_CASES, 1):
        print(f"  [Document {i}] {test['title']}")
        print(f"  Original Text ({len(test['text'].split())} words):")
        print(f"    \"{test['text']}\"")
        
        start_time = time.time()
        try:
            summary = t5_summarise(test["text"], max_length=60, min_length=15)
            infer_time_ms = (time.time() - start_time) * 1000
            print(f"  T5 Generated Summary ({len(summary.split())} words):")
            print(f"    \"{summary}\"")
            print(f"  Generation Time: {infer_time_ms:.1f} ms\n")
        except Exception as e:
            print(f"  [ERROR] T5 Summarizer failed: {e}\n")


def run_model_stats():
    print_banner("3. DATASET & EVALUATION METRICS")
    
    clean_data_path = _PIPELINE_DIR / "training_data_clean.json"
    if clean_data_path.exists():
        with open(clean_data_path, encoding="utf-8") as f:
            data = json.load(f)
        print(f"  Clean Training Samples : {len(data):,}")
        
        from collections import Counter
        counts = Counter(d.get("label", "unknown") for d in data)
        print("  Class Distribution:")
        for label, count in counts.most_common():
            pct = (count / len(data)) * 100
            print(f"    - {label:<24} : {count:>5,} samples ({pct:.1f}%)")
    else:
        print(f"  Training data file not found at {clean_data_path}")

    report_path = _PIPELINE_DIR / "preprocess_report.json"
    if report_path.exists():
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
        print("\n  Preprocessing Pipeline Stats:")
        for k, v in report.items():
            print(f"    - {k:<24} : {v}")


if __name__ == "__main__":
    print_banner("NORMIFY NLP PIPELINE — DISTILBERT & T5 RUNNER")
    print(f"  Python Version : {sys.version.split()[0]}")
    print(f"  PyTorch Version: {torch.__version__}")
    print(f"  CUDA Available : {torch.cuda.is_available()}")

    run_distilbert_evaluation()
    run_t5_evaluations()
    run_model_stats()

    print_banner("EVALUATION COMPLETE")
