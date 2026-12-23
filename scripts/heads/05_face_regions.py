#!/usr/bin/env python3
"""Step 05, face-regions: group every conditioned head's faces into face regions (group_head_regions.py; its --help
has the options, --sheets and --take-edit among them).

    python scripts/heads/05_face_regions.py [--breed beagle ...] [--sheets] [--take-edit BREED FILE]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from group_head_regions import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
