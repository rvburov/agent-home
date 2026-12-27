#!/bin/sh
set -eu
hooks=$(dirname "$0")
case "$(basename "$0")" in
  pre-commit) set -- staged ;;
  commit-msg) set -- message "$1" ;;
  pre-push) set -- push ;;
  *) exit 2 ;;
esac
exec sh "$hooks/agent-home-python.sh" "$hooks/agent-home-review.py" "$@"
