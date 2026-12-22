"""Registers an Openverse API client for side_profiles.py fetch --openverse, once.

    OPENVERSE_EMAIL=you@example.com .venv/bin/python scripts/breeds/openverse_register.py

The address comes only from OPENVERSE_EMAIL; Openverse mails it a link to verify. The client's id and secret are
kept in the macOS Keychain (service "openverse": account the client id, password the secret), where any project can
read them (security find-generic-password -s openverse -w), and in ~/.config/petpop/openverse.env (readable by you
alone); never in the repo. Openverse registers one client per address: register once, then reuse it.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ENV = Path.home() / ".config/petpop/openverse.env"


def main() -> None:
    email = os.environ.get("OPENVERSE_EMAIL")
    if not email:
        sys.exit("set OPENVERSE_EMAIL to the address Openverse should send its verification link to")
    if ENV.exists():
        sys.exit(f"{ENV} exists already: remove it to register again")
    body = json.dumps({"name": "PetPop breed silhouettes",
                       "description": "Finds openly licensed side-view photographs of dog breeds, to trace "
                                      "silhouettes for research on breed proportions.",
                       "email": email}).encode()
    req = urllib.request.Request("https://api.openverse.org/v1/auth_tokens/register/", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "PetPop-breed-profiles/0.1 (breed silhouette research)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    ENV.parent.mkdir(parents=True, exist_ok=True)
    ENV.touch(mode=0o600)
    ENV.write_text(f"OPENVERSE_CLIENT_ID={d['client_id']}\nOPENVERSE_CLIENT_SECRET={d['client_secret']}\n")
    subprocess.run(["security", "add-generic-password", "-U", "-s", "openverse", "-a", d["client_id"],
                    "-l", "Openverse API client", "-w", d["client_secret"]], check=False)
    print(f"registered {d.get('name')!r}; the client is in {ENV}. Open the link Openverse mails you to verify it.")


if __name__ == "__main__":
    main()
