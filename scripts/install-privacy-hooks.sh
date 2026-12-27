#!/bin/sh
# Compatible manual entry point. Leave the Git identity untouched.
set -eu
scripts=$(dirname "$0")
exec sh "$scripts/run-python.sh" "$scripts/ensure-privacy.py" --hooks-only
