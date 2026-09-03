"""
split_training_data.py — Split backend/pipeline/training_data.json into real vs dummy data.

Dummy = fully fabricated placeholder circulars, e.g.:
  "--- LABEL UPDATE ---\nSource: portal.gov.in\n...\nDownload PDF [450KB]"
Real = everything else (actual Federal Register notices and bare-law chunks,
including ones with an appended boilerplate sentence like "with immediate effect.").

Writes backend/pipeline/training_data.real.json and
backend/pipeline/training_data.dummy.json.
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
TRAINING_FILE = PROJECT_ROOT / "backend" / "pipeline" / "training_data.json"
REAL_FILE = PROJECT_ROOT / "backend" / "pipeline" / "training_data.real.json"
DUMMY_FILE = PROJECT_ROOT / "backend" / "pipeline" / "training_data.dummy.json"

DUMMY_MARKER = "portal.gov.in"


def main() -> None:
    with open(TRAINING_FILE, encoding="utf-8") as f:
        data = json.load(f)

    real, dummy = [], []
    for row in data:
        if DUMMY_MARKER in row.get("text", ""):
            dummy.append(row)
        else:
            real.append(row)

    with open(REAL_FILE, "w", encoding="utf-8") as f:
        json.dump(real, f, indent=2, ensure_ascii=False)
    with open(DUMMY_FILE, "w", encoding="utf-8") as f:
        json.dump(dummy, f, indent=2, ensure_ascii=False)

    print(f"Real:  {len(real):,} -> {REAL_FILE}")
    print(f"Dummy: {len(dummy):,} -> {DUMMY_FILE}")


if __name__ == "__main__":
    main()
