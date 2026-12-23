#!/usr/bin/env python3
"""Step 08, kit: every step 07 head ready to be its breed's kit head (colour regions and artwork masks on its UVs, a
default texture), and with --apply made so in Studio's part library (kit_heads.py; its --help has the options).

    python scripts/heads/08_kit.py [--breed beagle ...] [--apply]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit_heads import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
