#!/usr/bin/env bash
# Run from the target repository using a reviewed copy of Agent Home.
set -euo pipefail
if git config --get core.hooksPath >/dev/null; then
  echo 'Уже задан core.hooksPath. Подключите проверки к существующим хукам.' >&2
  exit 1
fi
hooks=$(git rev-parse --path-format=absolute --git-path hooks)
source_dir=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$hooks"
for name in pre-commit commit-msg pre-push; do
  if [[ -L "$hooks/$name" ]] || { [[ -e "$hooks/$name" ]] && ! cmp -s "$source_dir/privacy-hook.sh" "$hooks/$name"; }; then
    echo "Хук $name уже занят. Установка остановлена." >&2
    exit 1
  fi
done
# Git runs a reviewed snapshot, independent of the currently checked out branch.
if [[ -L "$hooks/agent-home-review.py" ]]; then
  echo 'Проверьте существующую ссылку на скрипт проверки.' >&2
  exit 1
fi
install -m 600 "$source_dir/privacy-review.py" "$hooks/agent-home-review.py"
for name in pre-commit commit-msg pre-push; do
  install -m 700 "$source_dir/privacy-hook.sh" "$hooks/$name"
done
