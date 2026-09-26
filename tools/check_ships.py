#!/usr/bin/env python3
"""Check what ships: secrets, local paths, placeholders, personal data, employer references,
oversized files, and (when run inside a git checkout) the commit author identity.

Exit 0 when clean. CI runs it without --release (contributors' commits are not authored
by the maintainer, and pull-request merge commits are authored by GitHub); verify_all.sh
runs it with --release, which also requires every commit to carry the maintainer identity.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTHOR_EMAIL = "77601626+ASM-21@users.noreply.github.com"
TEXT_EXT = {".py", ".md", ".toml", ".cff", ".yml", ".yaml", ".txt", ".sh", ".json", ".cfg"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "raw", ".venv", "venv"}

SECRET = [r"AKIA[0-9A-Z]{16}", r"ghp_[A-Za-z0-9]{36}", r"sk-[A-Za-z0-9]{32,}",
          r"-----BEGIN (RSA |EC )?PRIVATE KEY-----", r"xox[baprs]-[A-Za-z0-9-]{10,}"]
LOCAL_PATH = [r"/home/claude", r"/mnt/user-data", r"/tmp/raw", r"C:\\Users\\"]
PLACEHOLDER = [r"\bTODO\b", r"\bFIXME\b", r"\bXXX\b", r"example\.invalid", r"<your[ -]",
               r"\bYOUR_NAME\b", r"\bLorem ipsum\b"]
INTERNAL = [r"internal use only", r"\bconfidential\b", r"do not distribute"]
EMAIL = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
EMPLOYER = r"\bPPL\b"

# files allowed to mention the employer: the disclaimer and the checks that enforce it
EMPLOYER_OK = {"README.md", "tools/check_claims.py", "tools/check_ships.py",
               "tests/test_guard.py"}
# the checks and their tests necessarily contain the patterns they look for
SELF = {"tools/check_ships.py", "tests/test_guard.py"}


def files():
    for p in ROOT.rglob("*"):
        if p.is_dir() or any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        yield p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", action="store_true",
                    help="also require every commit to be authored and committed as the maintainer")
    release = ap.parse_args().release
    errs = []
    for p in files():
        rel = str(p.relative_to(ROOT))
        size = p.stat().st_size
        if size > 5 * 1024 * 1024:
            errs.append(f"[size] {rel} is {size / 1e6:.1f} MB")
        if p.suffix not in TEXT_EXT or rel == "LICENSE":
            continue
        text = p.read_text(errors="replace")
        if rel in SELF:
            continue
        for pat in SECRET:
            if re.search(pat, text):
                errs.append(f"[secret] {rel}: matches {pat}")
        for pat in LOCAL_PATH:
            if re.search(pat, text):
                errs.append(f"[path] {rel}: local path {pat}")
        for pat in PLACEHOLDER:
            if re.search(pat, text):
                errs.append(f"[placeholder] {rel}: {pat}")
        for pat in INTERNAL:
            if re.search(pat, text, re.I):
                errs.append(f"[internal] {rel}: '{pat}'")
        for m in re.findall(EMAIL, text):
            if m != AUTHOR_EMAIL and not m.endswith("@users.noreply.github.com"):
                errs.append(f"[email] {rel}: {m}")
        if rel not in EMPLOYER_OK and re.search(EMPLOYER, text):
            errs.append(f"[employer] {rel}: names the author's employer outside the disclaimer")

    if release and (ROOT / ".git").exists():
        try:
            out = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%ae|%ce"],
                                 capture_output=True, text=True, check=True).stdout
            for line in filter(None, out.splitlines()):
                a, c = line.split("|")
                if a != AUTHOR_EMAIL or c != AUTHOR_EMAIL:
                    errs.append(f"[git] commit authored/committed as {a} / {c}")
                    break
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            errs.append(f"[git] cannot read log: {exc}")

    if errs:
        print(f"check_ships: {len(errs)} problem(s)")
        for e in errs:
            print("  " + e)
        return 1
    print("check_ships: OK (no secrets, local paths, placeholders, stray emails, internal "
          "markers or employer references outside the disclaimer"
          + ("; commit identity correct)" if release else ")"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
