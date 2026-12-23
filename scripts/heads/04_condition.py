#!/usr/bin/env python3
"""Step 04, condition: condition every oriented head for symmetry (condition_dog_heads.py; its --help has the options).

    python scripts/heads/04_condition.py [--breed doberman ...] [--jobs 4] [--force | --retry-failed]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from condition_dog_heads import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
