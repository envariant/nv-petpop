#!/usr/bin/env python3
"""Print `export KEY=value` lines for the named keys of a .env file (Docker Compose's syntax), for make dev to load
the logins and vendor keys without the Docker stack's database, storage or GenAI profile (decision 153).

    eval "$(python scripts/env_pick.py .env PETPOP_STUDIO_PASSWORD TRIPO_API_KEY)"

A key already in the environment, or empty in the file, is left out; the last assignment of a key wins. Values may be
quoted ('...' or "..."); an unquoted value ends at a " #" comment. Values are shell-quoted, never printed otherwise.
"""
from __future__ import annotations

import os
import re
import shlex
import sys
from pathlib import Path

LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def value_of(raw: str) -> str:
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    if raw.startswith("#"):  # KEY=   # a comment: empty
        return ""
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def pick(text: str, keys: list[str], env: dict[str, str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in text.splitlines():
        m = LINE.match(line)
        if m and m.group(1) in keys and not line.lstrip().startswith("#"):
            found[m.group(1)] = value_of(m.group(2))
    return {k: v for k, v in found.items() if v and k not in env}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    path = Path(argv[0])
    if not path.is_file():
        return 0
    for k, v in pick(path.read_text(), argv[1:], dict(os.environ)).items():
        print(f"export {k}={shlex.quote(v)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
