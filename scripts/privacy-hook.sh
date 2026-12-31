#!/bin/sh
set -eu
hooks=$(dirname "$0")
case "$(basename "$0")" in
  pre-commit) set -- staged ;;
  commit-msg) set -- message "$1" ;;
  pre-push)
    # Only pass a remote name. A URL can contain credentials. Never probe a
    # different fetch server, a URL-only destination or multiple push URLs.
    case "${1-}" in
      ""|-*|*[!A-Za-z0-9_.-]*) set -- push ;;
      *)
        if [ "$1" != "${2-}" ] && [ -n "${2-}" ] &&
           [ "$(git remote get-url --all "$1" 2>/dev/null)" = "$2" ] &&
           [ "$(git remote get-url --push --all "$1" 2>/dev/null)" = "$2" ]; then
          set -- push "$1"
        else
          set -- push
        fi ;;
    esac ;;
  *) exit 2 ;;
esac
exec sh "$hooks/agent-home-python.sh" "$hooks/agent-home-review.py" "$@"
