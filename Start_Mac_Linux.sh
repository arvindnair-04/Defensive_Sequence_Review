#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
for executable in python3.13 python3.12 python3.11 python3; do
  if command -v "$executable" >/dev/null 2>&1; then
    exec "$executable" start.py "$@"
  fi
done
echo 'Install Python 3.11, 3.12 or 3.13, then rerun.' >&2
exit 1
