#!/bin/sh
# Build a consistent set of public profiles from any working directory.
set -eu
cd "$(dirname "$0")"
for executable in git python3 node; do
    command -v "$executable" >/dev/null 2>&1 || { echo "Missing dependency: $executable" >&2; exit 1; }
done
python3 -B -c 'import sys; sys.exit("Python 3.9 or newer is required") if sys.version_info < (3, 9) else None'
exec python3 -B -m tools.manage "$@"
