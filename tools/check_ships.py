#!/usr/bin/env python3
"""Check what ships: secrets, local paths, placeholders, personal data, employer references,
oversized files, and (when run inside a git checkout) the commit author identity.

Exit 0 when clean. CI runs it without --release (contributors' commits are not authored
by the maintainer, and pull-request merge commits are authored by GitHub); verify_all.sh
runs it with --release, which also requires every commit to carry the maintainer identity,
and with --history, which applies the same rules to every file version and commit message
reachable from HEAD, because a push publishes the whole history, not just the last tree.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTHOR_EMAIL = "77601626+ASM-21@users.noreply.github.com"
TEXT_EXT = {".py", ".md", ".toml", ".cff", ".yml", ".yaml", ".txt", ".sh", ".json", ".cfg",
            ".csv", ".dss"}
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
# addresses a commit message may carry: the maintainer's and the co-author trailer's
MESSAGE_EMAIL_OK = {AUTHOR_EMAIL, "noreply@anthropic.com"}
MAX_BYTES = 5 * 1024 * 1024


def files():
    for p in ROOT.rglob("*"):
        if p.is_dir() or any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        yield p


def scan_text(rel: str, text: str, where: str = "") -> list[str]:
    """Every rule that applies to one file's text; `where` prefixes history findings."""
    tag = f"{where}{rel}"
    if rel in SELF or Path(rel).suffix not in TEXT_EXT or rel == "LICENSE":
        return []
    errs = []
    for pat in SECRET:
        if re.search(pat, text):
            errs.append(f"[secret] {tag}: matches {pat}")
    for pat in LOCAL_PATH:
        if re.search(pat, text):
            errs.append(f"[path] {tag}: local path {pat}")
    for pat in PLACEHOLDER:
        if re.search(pat, text):
            errs.append(f"[placeholder] {tag}: {pat}")
    for pat in INTERNAL:
        if re.search(pat, text, re.I):
            errs.append(f"[internal] {tag}: '{pat}'")
    for m in re.findall(EMAIL, text):
        if m != AUTHOR_EMAIL and not m.endswith("@users.noreply.github.com"):
            errs.append(f"[email] {tag}: {m}")
    if rel not in EMPLOYER_OK and re.search(EMPLOYER, text):
        errs.append(f"[employer] {tag}: names the author's employer outside the disclaimer")
    return errs


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                          check=True).stdout


def scan_history(release: bool = False) -> list[str]:
    """Apply the file rules to every blob reachable from HEAD (each once, under the first
    path it was seen at) and the secret, path, internal-marker and employer rules to every
    commit and tag message. Addresses in messages are checked only for a release: a
    contributor's Signed-off-by trailer is legitimate in a pull request."""
    errs = []
    objs = [ln.split(" ", 1) for ln in git("rev-list", "--objects", "HEAD").splitlines()
            if " " in ln]
    batch = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"],
                           input="\n".join(sha for sha, _ in objs).encode() + b"\n",
                           capture_output=True, check=True).stdout
    pos = 0
    for sha, rel in objs:
        header_end = batch.index(b"\n", pos)
        _, kind, size = batch[pos:header_end].decode().split()
        size = int(size)
        body = batch[header_end + 1: header_end + 1 + size]
        pos = header_end + 1 + size + 1
        if kind != "blob":
            continue
        if size > MAX_BYTES:
            errs.append(f"[size] history {sha[:7]}:{rel} is {size / 1e6:.1f} MB")
        errs += scan_text(rel, body.decode(errors="replace"), where=f"history {sha[:7]}:")
    logs = git("log", "--format=%H%x00%B%x01", "HEAD")
    tags = git("for-each-ref", "--format=%(refname:short)%00%(contents)%01", "refs/tags")
    for rec in (logs + tags).split("\x01"):
        if "\x00" not in rec:
            continue
        ref, msg = rec.strip().split("\x00", 1)
        tag = f"message {ref[:12]}"
        for pat in SECRET + LOCAL_PATH:
            if re.search(pat, msg):
                errs.append(f"[message] {tag}: matches {pat}")
        for pat in INTERNAL:
            if re.search(pat, msg, re.I):
                errs.append(f"[message] {tag}: '{pat}'")
        for m in re.findall(EMAIL, msg) if release else []:
            if m not in MESSAGE_EMAIL_OK and not m.endswith("@users.noreply.github.com"):
                errs.append(f"[message] {tag}: {m}")
        if re.search(EMPLOYER, msg):
            errs.append(f"[message] {tag}: names the author's employer")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", action="store_true",
                    help="also require every commit to be authored and committed as the maintainer")
    ap.add_argument("--history", action="store_true",
                    help="also scan every file version and message reachable from HEAD")
    args = ap.parse_args()
    release = args.release
    errs = []
    for p in files():
        rel = str(p.relative_to(ROOT))
        size = p.stat().st_size
        if size > MAX_BYTES:
            errs.append(f"[size] {rel} is {size / 1e6:.1f} MB")
        if p.suffix in TEXT_EXT:
            errs += scan_text(rel, p.read_text(errors="replace"))

    if args.history and (ROOT / ".git").exists():
        try:
            errs += scan_history(release)
        except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as exc:
            errs.append(f"[git] cannot scan history: {exc}")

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
          + ("; whole history scanned" if args.history else "")
          + ("; commit identity correct)" if release else ")"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
