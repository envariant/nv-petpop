"""make dev reads the logins from .env, and the configured staff password wins on restart (decision 153)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from backend.api.db import Base, StaffUserRow, check_password, engine, seed_staff, session_factory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import env_pick  # noqa: E402

ENV = """# the Docker stack's
DATABASE_URL=postgresql://petpop@db/petpop
GENAI_PROFILE=tripo
PETPOP_STUDIO_PASSWORD="peb bles"  # quoted
PETPOP_STAFF_TOKEN=    # set for the kiosk
export TRIPO_API_KEY=abc # a comment
#PETPOP_STUDIO_USERS=nobody:admin:x
"""
KEYS = ["PETPOP_STUDIO_PASSWORD", "PETPOP_STUDIO_USERS", "PETPOP_STAFF_TOKEN", "TRIPO_API_KEY"]


def test_only_the_named_set_keys_are_picked():
    assert env_pick.pick(ENV, KEYS, {}) == {"PETPOP_STUDIO_PASSWORD": "peb bles", "TRIPO_API_KEY": "abc"}


def test_the_shell_wins_over_the_file():
    assert env_pick.pick(ENV, KEYS, {"PETPOP_STUDIO_PASSWORD": "mine"}) == {"TRIPO_API_KEY": "abc"}


def test_the_exports_are_shell_quoted(tmp_path):
    f = tmp_path / ".env"
    f.write_text(ENV)
    out = subprocess.run([sys.executable, str(ROOT / "scripts/env_pick.py"), str(f), *KEYS], capture_output=True,
                         text=True, check=True, env={"PATH": "/usr/bin:/bin"}).stdout
    got = subprocess.run(["sh", "-c", out + 'printf %s "$PETPOP_STUDIO_PASSWORD|$TRIPO_API_KEY|$DATABASE_URL"'],
                         capture_output=True, text=True, check=True, env={"PATH": "/usr/bin:/bin"}).stdout
    assert got == "peb bles|abc|"


def test_a_changed_password_takes_effect_and_others_are_left_alone(tmp_path):
    url = f"sqlite:///{tmp_path / 'db.sqlite'}"
    Base.metadata.create_all(engine(url))
    factory = session_factory(url)
    seed_staff(factory, [("curator", "curator", "old"), ("admin", "admin", "old")])
    seed_staff(factory, [("curator", "curator", "new")])
    with factory() as db:
        curator, admin = db.get(StaffUserRow, "curator"), db.get(StaffUserRow, "admin")
        assert check_password("new", curator.password_hash) and not check_password("old", curator.password_hash)
        assert check_password("old", admin.password_hash)
    before = curator.password_hash
    seed_staff(factory, [("curator", "curator", "new")])
    with factory() as db:
        assert db.get(StaffUserRow, "curator").password_hash == before  # unchanged password: not rehashed
