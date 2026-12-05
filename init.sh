#!/bin/sh
# Initialize local rule sources and build Surge outputs from any working directory.
set -eu
cd "$(dirname "$0")"
for executable in git python3; do
    command -v "$executable" >/dev/null 2>&1 || { echo "Missing dependency: $executable" >&2; exit 1; }
done
python3 -B -c 'import sys; sys.exit("Python 3.9 or newer is required") if sys.version_info < (3, 9) else None'
exec python3 -B tools/manage.py "$@"
