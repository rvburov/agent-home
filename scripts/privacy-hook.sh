#!/bin/sh
set -eu
review="$(dirname "$0")/agent-home-review.py"
case "$(basename "$0")" in
  pre-commit) exec python3 -I "$review" staged ;;
  commit-msg) exec python3 -I "$review" message "$1" ;;
  pre-push) exec python3 -I "$review" push ;;
  *) exit 2 ;;
esac
