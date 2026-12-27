"""Preview and recheck one Agent Home worktree. Called by worktree.sh."""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def worktrees():
    for entry in git("worktree", "list", "--porcelain", "-z").split(b"\0\0"):
        if entry:
            yield dict(field.decode().partition(" ")[::2] for field in entry.split(b"\0"))


def remote_state(base, ref):
    if b"origin" not in git("remote").splitlines():
        require(not git("remote"), "Уточните удаленный репозиторий.")
        target = git("rev-parse", "--verify", base).strip().decode()
        return target, None, b""

    # Do not infer existence or integration from stale remote-tracking refs.
    urls = git("remote", "get-url", "--all", "origin")
    require(len(urls.splitlines()) == 1 and urls == git("remote", "get-url", "--push", "--all", "origin"),
            "Адреса чтения и отправки различаются. Нужна ручная проверка.")
    rows = git("ls-remote", "--symref", "origin", "HEAD", base, ref).decode().splitlines()
    default = [line.split()[1] for line in rows if line.startswith("ref: ")]
    require(len(default) == 1 and default[0] != ref, "Основная ветка неизвестна или защищена.")
    tips = {name: oid for oid, name in (row.split("\t") for row in rows if not row.startswith("ref: "))}
    require(base in tips, "На origin нет целевой ветки.")
    for name in (base, ref):
        if name in tips:
            # Fetch missing commits without changing local branches.
            if subprocess.run(["git", "cat-file", "-e", tips[name] + "^{commit}"],
                              stderr=subprocess.DEVNULL).returncode:
                git("fetch", "--no-tags", "--no-write-fetch-head", "origin", name)
                git("cat-file", "-e", tips[name] + "^{commit}")
    return tips[base], tips.get(ref), urls


def windows_folder_size(folder):
    """Check exclusive read access without modifying files or following junctions."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_file = kernel.CreateFileW
    open_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                          wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    open_file.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL
    generic_read, open_existing = 0x80000000, 3
    backup_semantics, open_reparse_point = 0x02000000, 0x00200000
    total = 0
    pending = [folder]
    while pending:
        path = pending.pop()
        info = path.lstat()
        require(not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "Найдена ссылка или точка подключения. Проверьте папку вручную.")
        handle = open_file(str(path), generic_read, 0, None, open_existing,
                           backup_semantics | open_reparse_point, None)
        require(handle != wintypes.HANDLE(-1).value,
                "Папку или файл использует процесс либо доступ ограничен. Очистка остановлена.")
        require(close(handle), "Не удалось завершить проверку занятости.")
        if stat.S_ISDIR(info.st_mode):
            pending.extend(path.iterdir())
        else:
            total += info.st_size
    return (total + 1023) // 1024


def folder_state(tree, folder):
    require("locked" not in tree and "prunable" not in tree, "Рабочая папка заблокирована или недоступна.")
    require(folder.is_dir() and folder.resolve() == folder, "Проверьте расположение рабочей папки.")
    require(folder not in (Path.cwd(), *Path.cwd().parents), "Выполните проверку из основной папки.")
    if os.name == "nt":
        size = windows_folder_size(folder)
    else:
        size = int(subprocess.check_output(["du", "-sk", folder], stderr=subprocess.DEVNULL).split()[0])
    print(f"Рабочая папка занимает {size} КиБ, включая кеши и сборки.")
    status = git("-C", folder, "status", "--porcelain", "-z", "--untracked-files=all",
                 "--ignore-submodules=none")
    tracked = git("-C", folder, "ls-files", "-v", "-z").split(b"\0")
    require(not any(item[:1].islower() or item.startswith(b"S ") for item in tracked),
            "Git пропускает проверку части отслеживаемых файлов. Проверьте их вручную.")
    ignored = git("-C", folder, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    files = ignored.split(b"\0")[:-1]
    caches = [f for f in files if b"__pycache__" in f.split(b"/") and f.endswith(b".pyc")]
    print(f"Кеш Python: {len(caches)}. Другие игнорируемые файлы: {len(files) - len(caches)}.")
    require(not status, "Есть изменения или новые файлы. Сначала сохраните их.")
    require(len(caches) == len(files), "Проверьте и сохраните игнорируемые данные до очистки.")
    require(not (folder / ".gitmodules").exists(), "Проверьте подмодули вручную.")
    for marker in ("rebase-apply", "rebase-merge", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                   "BISECT_START", "sequencer", "index.lock"):
        entry = git("-C", folder, "rev-parse", "--path-format=absolute", "--git-path", marker)
        require(not Path(os.fsdecode(entry.rstrip(b"\n"))).exists(), "В папке не завершена операция Git.")
    if os.name != "nt":
        try:
            busy = subprocess.run(["lsof", "-nP", "-t", "+D", folder], capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            raise SystemExit("Не удалось проверить занятость через lsof. Очистка остановлена.")
        require(not busy.stdout, "Папку использует процесс. Закройте его перед очисткой.")
        require(busy.returncode == 1 and not busy.stderr, "Не удалось подтвердить, что папка свободна.")
    info = folder.stat()
    return size, (info.st_dev, info.st_ino, ignored)


def main(base, action, name, *options):
    require((action == "finish" and not options) or
            (action == "remove" and len(options) == 2 and options[0] in ("--local", "--remote")),
            "Сначала выполните finish <имя>. После согласия укажите remove <имя> --local или --remote и код.")
    name = name.removeprefix("agent/")
    require(re.fullmatch("[a-z0-9][a-z0-9-]{0,29}", name), "Нужно короткое имя задачи Agent Home.")
    branch = "agent/" + name
    ref = "refs/heads/" + branch
    base_ref = "refs/heads/" + base
    primary, *others = worktrees()
    root = Path(primary["worktree"])
    folder = root / ".agents" / "worktrees" / name
    require(ref not in (base_ref, primary.get("branch")), "Удалять основную или целевую ветку нельзя.")
    require(git("rev-parse", "--is-shallow-repository").strip() == b"false", "Нужна полная история.")
    trees = [t for t in others if t.get("branch") == ref or Path(t["worktree"]) == folder]
    require(len(trees) <= 1, "Ветка используется несколькими рабочими папками.")
    local = []
    for row in git("for-each-ref", "--format=%(refname) %(objectname) %(symref)", ref).decode().splitlines():
        found, oid, symbolic = row.split(" ", 2)
        require(found == ref and not symbolic, "Неоднозначная или символическая локальная ветка.")
        local.append(oid)
    target, remote, urls = remote_state(base_ref, ref)
    print(f"Цель: {base}. Задача: {branch}.")
    print("Локальная ветка:", "есть" if local else "нет", "· ветка на origin:", "есть" if remote else "нет")
    size, folder_id = 0, None
    if trees:
        tree = trees[0]
        require(tree.get("branch") == ref and Path(tree["worktree"]) == folder and local == [tree["HEAD"]],
                "Ветка и папка задачи не совпадают.")
        size, folder_id = folder_state(tree, folder)
    else:
        require(not os.path.lexists(folder), "На месте рабочей папки есть неизвестные данные.")
    for oid in local + ([remote] if remote else []):
        require(subprocess.run(["git", "merge-base", "--is-ancestor", oid, target],
                               stderr=subprocess.DEVNULL).returncode == 0,
                "Слияние всех коммитов с целью не подтверждено. Очистка остановлена.")

    # The code binds a choice to the reviewed state. It is not user authorization.
    state = (root, base_ref, target, ref, local, remote, urls, size, folder_id)
    choices = {}
    if local:
        choices["--local"] = "локальную ветку" + (" и рабочую папку" if trees else "")
    if remote:
        choices["--remote"] = "ветку на origin"
    codes = {key: hashlib.sha256(repr((state, key)).encode()).hexdigest()[:16] for key in choices}
    if action == "finish":
        if not choices:
            print("Удалять нечего.")
        for key, label in choices.items():
            print(f"Удалить {label}? Только после согласия: remove {name} {key} {codes[key]}")
        return

    choice, code = options
    require(codes.get(choice) == code, "Состояние или выбор изменились. Повторите finish и уточните согласие.")
    if choice == "--remote":
        # Only the exact reviewed tip of this non-default task branch may be deleted.
        git("push", "--force-with-lease=" + ref + ":" + remote, "origin", ":" + ref)
        require(not git("ls-remote", "--heads", "origin", ref), "Проверьте результат удаления на origin.")
        print("Ветка задачи удалена с origin. Локальные данные сохранены.")
        return
    if trees:
        git("worktree", "remove", str(folder))
        require(not os.path.lexists(folder), "Проверьте результат удаления папки.")
        print(f"Папка удалена. Оценка освобожденного места: {size} КиБ.")
    require(not any(t.get("branch") == ref for t in worktrees()), "Ветка снова используется.")
    git("update-ref", "--no-deref", "-d", ref, local[0])
    print("Локальная ветка задачи удалена. Удаленный репозиторий не изменен.")


if __name__ == "__main__":
    os.environ.update(GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    try:
        require(len(sys.argv) >= 4, "Укажите имя задачи.")
        main(*sys.argv[1:])
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError):
        sys.exit("Ошибка проверки или операции Git. Сверьте состояние до дальнейших действий.")
