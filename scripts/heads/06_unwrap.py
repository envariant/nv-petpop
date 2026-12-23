#!/usr/bin/env python3
"""Step 06, unwrap: seam at the back, Minimum Stretch UVs, the artwork's diffuse colour baked onto them
(unwrap_heads.py; its --help has the options, --sheets among them).

    python scripts/heads/06_unwrap.py [--breed beagle ...] [--jobs 4] [--size 2048] [--sheets]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from unwrap_heads import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
