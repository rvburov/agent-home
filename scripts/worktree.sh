#!/usr/bin/env bash
#
# Управление рабочими папками агентов. Нужен Bash 3.2 или новее.
# Запускайте из целевого проекта. См. rules/multi-agent-development.md.
#
#   worktree.sh check         показать состояние и пересечения по файлам
#   worktree.sh new <имя>     создать рабочую папку и ветку agent/<имя>
#   worktree.sh sync          перенести свою ветку на актуальную основную
#   worktree.sh merge <имя>   объединить локально, если нет origin
#   worktree.sh finish <имя>  проверка и вопрос об очистке без удаления
#   worktree.sh remove <имя> --local|--remote <код>  только после согласия
#
# Перед командой допустимо --base <ветка>. Только remove --remote меняет origin.
# Если проект содержит Scripts/worktree.sh, используйте его собственный скрипт.
set -euo pipefail

REMOTE=origin
MAX_NAME=30
RECENT_DAYS=30
SEP=$'\037'   # не табуляция: read склеил бы пустые поля

die()  { echo "Ошибка: $*" >&2; exit 1; }
note() { echo "  $*"; }

git rev-parse --git-dir > /dev/null 2>&1 || die "запускать внутри папки проекта"

MAIN=$(git worktree list --porcelain | sed -n '1s/^worktree //p')
HERE=$(git rev-parse --show-toplevel)
AGENTS_ROOT="$MAIN/.agents/worktrees"

if [[ "$(git -C "$MAIN" ls-files Scripts/worktree.sh)" == Scripts/worktree.sh ]]; then
  die "у проекта свой скрипт — Scripts/worktree.sh"
fi

has_remote() { git remote get-url "$REMOTE" > /dev/null 2>&1; }

# Явная цель, настройка проекта, фактическая ветка по умолчанию.
BASE=$(git config --local --get agenthome.base || true)
if [[ "${1:-check}" == --base ]]; then
  [[ -n "${2:-}" ]] || die "нужно имя целевой ветки"
  BASE="$2"
  shift 2
fi
if ! has_remote && [[ -n "$(git remote)" ]]; then
  die "нет origin при других remote — уточните репозиторий"
fi
if [[ -z "$BASE" ]]; then
  if has_remote; then
    BASE=$(git ls-remote --symref "$REMOTE" HEAD 2>/dev/null |
      awk '$1 == "ref:" && $3 == "HEAD" {sub(/^refs\/heads\//,"",$2); print $2}') || BASE=""
    if [[ -z "$BASE" && "${1:-check}" == check ]]; then
      BASE=$(git symbolic-ref -q "refs/remotes/$REMOTE/HEAD" || true)
      BASE=${BASE#refs/remotes/$REMOTE/}
    fi
  else
    # Без сервера и явной настройки не выбираем между несколькими кандидатами.
    BASE=$(git for-each-ref --format='%(refname:lstrip=2)' refs/heads |
      awk '!/^agent\// {name=$0; n++} END {if (n==1) print name}')
  fi
fi
[[ -n "$BASE" ]] || die "целевая ветка неоднозначна — уточните ее и укажите --base"
[[ "$BASE" != -* ]] && git check-ref-format "refs/heads/$BASE" >/dev/null 2>&1 \
  || die "недопустимое имя целевой ветки"

case "${1:-check}" in
  finish|remove)
    exec sh "$(dirname "$0")/run-python.sh" "$(dirname "$0")/worktree_cleanup.py" "$BASE" "$@"
    ;;
esac

TARGET="$BASE"
if has_remote; then
  TARGET="$REMOTE/$BASE"
  if ! git show-ref -q --verify "refs/remotes/$TARGET"; then
    git fetch -q --no-tags "$REMOTE" "refs/heads/$BASE:refs/remotes/$TARGET" 2>/dev/null \
      || die "целевая ветка недоступна на origin"
  fi
else
  git show-ref -q --verify "refs/heads/$BASE" || die "нет указанной локальной ветки"
fi

refresh() {
  has_remote || return 0
  git fetch --quiet --prune "$REMOTE" 2> /dev/null \
    || note "нет связи с GitHub — сравниваю с последним полученным состоянием"
}

# путь SEP ветка SEP признаки (locked, prunable)
worktrees() {
  git worktree list --porcelain | awk '
    /^worktree / { if (p != "") print p "\037" br "\037" fl; p = substr($0, 10); br = ""; fl = "" }
    /^branch /   { br = substr($0, 19) }
    /^locked/    { fl = fl "locked," }
    /^prunable/  { fl = fl "prunable," }
    END          { if (p != "") print p "\037" br "\037" fl }'
}

# Папка по имени папки, ветки или ветки без приставки agent/.
resolve() {
  local hit
  hit=$(worktrees | awk -F '\037' -v n="$1" '
    { k = split($1, s, "/") } $2 == n || $2 == "agent/" n || s[k] == n')
  if [[ $(printf '%s\n' "$hit" | awk 'NF { c++ } END { print c + 0 }') -gt 1 ]]; then
    die "найдено несколько папок — укажите ветку целиком"
  fi
  printf '%s' "$hit"
}

dirty_count() { git -C "$1" status --porcelain | wc -l | tr -d ' '; }

# Сколько коммитов ветки нет в основной. Коммиты, перенесенные на GitHub кнопкой
# Rebase and merge, получают другой хеш, поэтому сравнивается и содержание.
missing() {
  local n
  n=$(git rev-list --count "$TARGET..$1")
  if [[ "$n" != 0 && $(git rev-list --count --merges "$TARGET..$1") == 0 ]]; then
    n=$(git cherry "$TARGET" "$1" | awk '/^\+/ { c++ } END { print c + 0 }')
  fi
  echo "$n"
}

# Файлы, которые меняет ветка $1; с папкой $2 — еще и незакоммиченные.
touched() {
  if [[ -n "$1" ]]; then git diff --name-only "$TARGET...$1" 2> /dev/null || true; fi
  if [[ -n "${2:-}" ]]; then
    git -C "$2" diff --name-only HEAD
    git -C "$2" ls-files --others --exclude-standard
  fi
}

cmd_check() {
  local path branch flags dirty n b when problems=0 claims shared old=0
  refresh
  claims=$(mktemp)
  echo "Основная ветка: $TARGET"

  while IFS="$SEP" read -r path branch flags; do
    echo
    if [[ "$path" == "$MAIN" ]]; then
      echo "[основная папка] ветка ${branch:-(без ветки)}"
      if [[ "$branch" != "$BASE" ]]; then
        note "ВНИМАНИЕ: основная папка не на $BASE"
        problems=$((problems + 1))
      fi
    else
      echo "[рабочая папка] ветка ${branch:-(без ветки)}"
    fi
    if [[ "$flags" == *prunable* ]]; then
      note "ВНИМАНИЕ: папки на диске нет, а Git ее помнит (git worktree prune)"
      problems=$((problems + 1))
      continue
    fi
    if [[ "$flags" == *locked* ]]; then note "заблокирована: в ней работает программа-агент"; fi
    dirty=$(dirty_count "$path")
    if [[ "$dirty" != 0 ]]; then
      note "НЕ ЗАКОММИЧЕНО изменений: $dirty"
      problems=$((problems + 1))
    fi
    if [[ -n "$branch" ]]; then
      n=$(missing "$branch")
      b=$(git rev-list --count "$branch..$TARGET")
      if [[ "$n" != 0 ]]; then
        note "НЕ В $TARGET коммитов: $n"
        git log --no-show-signature -n 5 --format='      %h' "$TARGET..$branch"
        problems=$((problems + 1))
      elif [[ "$path" != "$MAIN" && "$dirty" == 0 ]]; then
        note "перед предложением очистки проверьте задачу командой finish"
      fi
      if [[ "$b" != 0 ]]; then note "$TARGET впереди на $b"; fi
    fi
    touched "$branch" "$path" | sort -u | sed "s|\$|$SEP${branch:-HEAD}|" >> "$claims"
  done < <(worktrees)

  # Ветки без папки: местные и на GitHub.
  while IFS="$SEP" read -r branch when; do
    case "$branch" in "$BASE" | "$REMOTE" | "$REMOTE/HEAD" | "$REMOTE/$BASE") continue ;; esac
    if worktrees | awk -F '\037' -v b="${branch#"$REMOTE"/}" '$2 == b { f = 1 } END { exit !f }'; then
      continue
    fi
    if [[ "$branch" == "$REMOTE"/* ]] && git show-ref -q --verify "refs/heads/${branch#"$REMOTE"/}"; then
      continue
    fi
    n=$(missing "$branch")
    if [[ "$n" == 0 ]]; then continue; fi
    if (( when < $(date +%s) - RECENT_DAYS * 86400 )); then old=$((old + 1)); continue; fi
    echo
    echo "[ветка без папки] $branch"
    note "НЕ В $TARGET коммитов: $n, последний: $(git rev-parse --short "$branch")"
    problems=$((problems + 1))
    touched "$branch" | sort -u | sed "s|\$|$SEP$branch|" >> "$claims"
  done < <(git for-each-ref refs/heads "refs/remotes/$REMOTE" \
             --format="%(refname:short)$SEP%(committerdate:unix)")
  if [[ "$old" != 0 ]]; then
    echo
    note "и еще невлитых веток старше $RECENT_DAYS дней: $old (git branch -a --no-merged $TARGET)"
  fi

  shared=$(awk -F '\037' '
    { c[$1]++; who[$1] = who[$1] (c[$1] > 1 ? ", " : "") $2 }
    END { for (f in c) if (c[f] > 1) print "  " who[f] }' "$claims" | sort)
  rm -f "$claims"
  if [[ -n "$shared" ]]; then
    echo
    echo "ПЕРЕСЕЧЕНИЕ: одни и те же файлы меняют в нескольких ветках"
    printf '%s\n' "$shared" | sed -n '1,20p'
    problems=$((problems + 1))
  fi

  echo
  if [[ "$problems" == 0 ]]; then
    echo "ИТОГ: все влито, незакоммиченного нет."
  else
    echo "ИТОГ: требует внимания мест: $problems — показать пользователю."
  fi
}

# Рабочие папки не должны попадать в Git. Запись местная, файлы проекта не меняются.
ignore_worktrees() {
  local dir exclude
  exclude="$(git -C "$MAIN" rev-parse --path-format=absolute --git-common-dir)/info/exclude"
  for dir in .agents/worktrees .claude/worktrees; do
    if ! git -C "$MAIN" check-ignore -q "$dir/x"; then
      mkdir -p "${exclude%/*}"
      echo "$dir/" >> "$exclude"
    fi
  done
}

cmd_new() {
  local name="${1:-}" dest branch
  [[ "${CLAUDE_CODE_REMOTE:-}" != true ]] || die "в облачной копии работайте в ней самой, без рабочих папок"
  [[ -n "$name" ]] || die "укажите имя: worktree.sh new <имя>"
  if [[ ! "$name" =~ ^[a-z0-9][a-z0-9-]*$ || ${#name} -gt $MAX_NAME ]]; then
    die "имя — строчная латиница, цифры и дефис, не длиннее $MAX_NAME знаков"
  fi
  branch="agent/$name"
  dest="$AGENTS_ROOT/$name"
  refresh
  if git show-ref -q --verify "refs/heads/$branch" \
      || git show-ref -q --verify "refs/remotes/$REMOTE/$branch"; then
    die "ветка $branch уже есть — возьмите другое имя"
  fi
  [[ ! -e "$dest" ]] || die "папка для этой ветки уже есть"

  ignore_worktrees
  mkdir -p "$AGENTS_ROOT"
  git worktree add -q --no-track -b "$branch" "$dest" "$TARGET" >/dev/null 2>&1 \
    || die "не удалось создать рабочую папку"
  echo "Создана рабочая папка относительно корня проекта: .agents/worktrees/$name"
  echo "Ветка: $branch от $TARGET ($(git rev-parse --short "$TARGET"))"
  if [[ -f "$dest/.gitmodules" ]]; then
    note "вложенные репозитории (submodule) не скачаны; без нужды не скачивать: они большие"
  fi
  if [[ "$TARGET" != "$BASE" ]] && git show-ref -q --verify "refs/heads/$BASE" \
      && [[ $(git rev-list --count "$TARGET..$BASE") != 0 ]]; then
    note "ВНИМАНИЕ: в локальной $BASE есть неотправленные коммиты, в новую ветку они не вошли"
  fi
  echo "Дальше работать только в этой папке."
}

cmd_sync() {
  local branch
  [[ "$HERE" != "$MAIN" ]] || die "sync запускается в рабочей папке, а не в основной"
  branch=$(git branch --show-current)
  [[ -n "$branch" ]] || die "папка не на ветке"
  [[ -z "$(git status --porcelain --untracked-files=no)" ]] || die "есть незакоммиченные правки — сначала коммит"
  refresh
  if ! git rebase -q "$TARGET" >/dev/null 2>&1; then
    echo "Не удалось перенести на $TARGET. При конфликте решить его и выполнить git rebase --continue," >&2
    echo "или отменить перенос: git rebase --abort." >&2
    exit 1
  fi
  echo "Ветка $branch стоит на свежей $TARGET. Теперь повторить проверки проекта."
}

cmd_merge() {
  local name="${1:-}" hit path branch _flags
  if has_remote; then
    die "у проекта есть GitHub: готовое отправляют из рабочей папки, только с разрешения пользователя: git push $REMOTE HEAD:$BASE"
  fi
  [[ -n "$name" ]] || die "укажите имя: worktree.sh merge <имя>"
  hit=$(resolve "$name")
  [[ -n "$hit" ]] || die "рабочая папка не найдена"
  IFS="$SEP" read -r path branch _flags <<< "$hit"
  [[ "$path" != "$MAIN" && -n "$branch" ]] || die "нечего вливать: это основная папка или папка без ветки"
  [[ "$(dirty_count "$path")" == 0 ]] || die "в рабочей папке есть незакоммиченное — сначала коммит"
  git merge-base --is-ancestor "$BASE" "$branch" \
    || die "$BASE ушла вперед — сначала sync в рабочей папке и проверки"
  [[ "$(git -C "$MAIN" branch --show-current)" == "$BASE" ]] || die "основная папка не на $BASE"
  [[ -z "$(git -C "$MAIN" status --porcelain --untracked-files=no)" ]] \
    || die "в основной папке незакоммиченные правки — разобрать их с пользователем"
  git -C "$MAIN" merge -q --ff-only "$branch" >/dev/null 2>&1 \
    || die "не удалось объединить ветки перемоткой вперед"
  echo "Ветка $branch влита в $BASE. После проверок выполните finish и спросите об очистке."
}

case "${1:-check}" in
  check)  cmd_check ;;
  new)    cmd_new "${2:-}" ;;
  sync)   cmd_sync ;;
  merge)  cmd_merge "${2:-}" ;;
  *)      die "неизвестная команда; есть: check, new, sync, merge, finish, remove" ;;
esac
