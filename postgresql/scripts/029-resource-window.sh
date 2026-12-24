#!/usr/bin/env bash
# Fixed Chapter 029 phase; no direct psql or arbitrary labels.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
exec python3 "$script_dir/029-resource-lab.py" "$@"
