#!/usr/bin/env bash
# Compatibility entrypoint; the guarded Python helper owns all capture logic.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
if [[ "$#" == 1 && "$1" == "--help" ]]; then
  echo "Usage: bash 026-collect-lab-triage.sh LABEL"
  echo "Non-root Chapter 004 owner, PG_LAB_ROOT, Python 3 and PG18 psql required."
  echo "Creates a private v2 evidence bundle with explicit execution/validation status."
  exit 0
fi
[[ "$#" == 1 && "$1" =~ ^[A-Za-z0-9_-]{1,32}$ ]] || { echo "Use --help or a simple label" >&2; exit 2; }
exec python3 "$script_dir/026-triage-lab.py" collect "$1"
