#!/usr/bin/env bash
# Verify SaturationPoint from nothing: throwaway venv, clean install, every test, the
# claims guard and the ship check. Builds the venv in a temp dir with --copies so it works
# on filesystems without symlink support.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VENV="$(mktemp -d)/venv"
python3 -m venv --copies "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -e "$HERE[dev,validation]"
cd "$HERE"
"$VENV/bin/python" -m pytest -q
"$VENV/bin/python" tools/check_claims.py
"$VENV/bin/python" tools/check_ships.py --release --history
echo "verify_all: ALL GREEN"
