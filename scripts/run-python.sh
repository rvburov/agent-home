#!/bin/sh
# Shared by Git for Windows, Git Bash and POSIX shells. Preserve hook stdin.
set -eu
usable_python() {
  "$@" -I -c 'import sys; sys.exit(sys.version_info < (3, 9))' </dev/null >/dev/null 2>&1
}
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    if usable_python py -3; then exec py -3 -I -X utf8 "$@"; fi
    ;;
esac
for interpreter in python3 python; do
  if usable_python "$interpreter"; then exec "$interpreter" -I -X utf8 "$@"; fi
done
echo 'Agent Home: требуется Python 3.9 или новее.' >&2
exit 2
