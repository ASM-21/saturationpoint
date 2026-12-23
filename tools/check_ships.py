#!/usr/bin/env python3
"""Check what ships: secrets, local paths, placeholders, personal data, employer references,
oversized files, and (when run inside a git checkout) the commit author identity.

Exit 0 when clean. CI runs it without --release (contributors' commits are not authored
by the maintainer, and pull-request merge commits are authored by GitHub); verify_all.sh
runs it with --release, which also requires every commit to carry the maintainer identity
(as author, and as committer unless GitHub committed it when a pull request was merged on
the website, which records GitHub's own noreply address as committer), and with --history, which applies the same rules to every file version and commit message
reachable from HEAD, because a push publishes the whole history, not just the last tree.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTHOR_EMAIL = "77601626+ASM-21@users.noreply.github.com"
# GitHub's own identity on commits it creates when a pull request is merged on the website.
GITHUB_WEB_COMMITTER = "noreply@github.com"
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
# The author's employer is never written in this repository, not even here. It is
# recognised by the SHA-256 of its upper-cased short name, so this check works without
# naming anyone. Tests point it at a stand-in name through the environment.
EMPLOYER_SHA256 = os.environ.get(
    "CHECK_SHIPS_EMPLOYER_SHA256",
    "cd23052ed4265b148e1d8c14f842d150d348fcd3a52ee838872651cc8ad8520c")

# Older commits named the employer in the README disclaimer and in the checks that
# enforced it. History cannot be rewritten, so the history scan tolerates those files;
# the current tree tolerates none.
LEGACY_EMPLOYER_OK = {"README.md", "tools/check_claims.py", "tools/check_ships.py",
                      "tests/test_guard.py"}


def names_employer(text: str) -> bool:
    return any(hashlib.sha256(w.upper().encode()).hexdigest() == EMPLOYER_SHA256
               for w in set(re.findall(r"\b[A-Za-z]{2,6}\b", text)))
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
    if not (where and rel in LEGACY_EMPLOYER_OK) and names_employer(text):
        errs.append(f"[employer] {tag}: names the author's employer")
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
        if names_employer(msg):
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
                if a != AUTHOR_EMAIL or c not in (AUTHOR_EMAIL, GITHUB_WEB_COMMITTER):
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
          "markers or employer references"
          + ("; whole history scanned" if args.history else "")
          + ("; commit identity correct)" if release else ")"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
