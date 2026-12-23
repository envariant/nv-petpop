#!/usr/bin/env python3
"""Step 07, vector-map: every head's own vector map (its regions as splines with a fixed number of nodes, symmetric,
the eyes on one line), and its UVs and colour moved onto it (vector_map_heads.py; its --help has the options).

    python scripts/heads/07_vector_map.py [--breed beagle ...] [--jobs 4] [--budget 3000] [--sheets]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vector_map_heads import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
