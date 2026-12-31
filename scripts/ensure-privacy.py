"""Reconcile local protection in the current Git project, using trusted Agent Home files."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parent
HOOKS = ("pre-commit", "commit-msg", "pre-push")
MANIFEST = "agent-home-privacy.json"
# Last installer without a manifest. Never infer ownership from a filename alone.
OLD_HOOK = "c60824a59141d2556a1f70ba39ba4897934d10fc04531dfcea668bb2a2de51d5"
OLD_REVIEW = "defc2f83156d99965a5117dd308e5156a0508ad7c7c6d068a3792ccacea592ab"


def git(*args, optional=False, env=None):
    result = subprocess.run(["git", *args], input=b"", capture_output=True, env=env)
    if optional and result.returncode == 1:
        return None
    result.check_returncode()
    return result.stdout.rstrip(b"\n")


def require(condition, message):
    if not condition:
        raise SystemExit("Agent Home: " + message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_path(path, directory=False):
    if os.path.lexists(path):
        info = path.lstat()
        valid = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
        require(valid and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "неожиданный тип файла или ссылка в каталоге хуков.")


def replace(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            tmp.chmod(mode)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def reconcile(hooks, *, check=False):
    sources = {"agent-home-review.py": "privacy-review.py", "agent-home-python.sh": "run-python.sh",
               **dict.fromkeys(HOOKS, "privacy-hook.sh")}
    desired = {name: (SOURCE / source).read_bytes().replace(b"\r\n", b"\n")
               for name, source in sources.items()}
    manifest = hooks / MANIFEST
    check_path(manifest)
    if manifest.exists():
        record = json.loads(manifest.read_bytes())
        require(isinstance(record, dict) and record.get("format") == "agent-home-v1"
                and isinstance(record.get("files"), dict), "неизвестный формат учёта хуков.")
        owned = record["files"]
    else:
        owned = {**dict.fromkeys(HOOKS, OLD_HOOK), "agent-home-review.py": OLD_REVIEW}

    # Check every destination before the first write, including hooks from other tools.
    pending = []
    for name, data in desired.items():
        path = hooks / name
        check_path(path)
        if path.exists():
            current = path.read_bytes()
            require(current == data or digest(current.replace(b"\r\n", b"\n")) == owned.get(name),
                    f"обнаружен сторонний или изменённый файл {name}. Установка остановлена.")
            if current == data and (name not in HOOKS or os.access(path, os.X_OK)):
                continue
        pending.append(name)

    if check:
        require(not pending, "хуки или скрипты отсутствуют, устарели или недоступны.")

    for name in pending:
        replace(hooks / name, desired[name], 0o700 if name in HOOKS else 0o600)
    expected = {key: digest(data) for key, data in desired.items()}
    state = json.dumps({"format": "agent-home-v1", "files": expected}, sort_keys=True).encode()
    changed = bool(pending) or not manifest.exists() or manifest.read_bytes() != state
    require(not (check and changed), "файл контрольных сумм отсутствует или устарел.")
    if changed:
        replace(manifest, state, 0o600)
    for name, checksum in expected.items():
        path = hooks / name
        require(digest(path.read_bytes()) == checksum and (name not in HOOKS or os.access(path, os.X_OK)),
                "не удалось подтвердить установку хуков.")
    return changed


def ensure_author(*, check=False):
    safe = runpy.run_path(str(SOURCE / "privacy-review.py"))["safe_identity"]
    # A temporary override in the agent process must not mask the usual Git identity.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_")) and k != "EMAIL"}

    def safe_pair(environment):
        for role in ("AUTHOR", "COMMITTER"):
            result = subprocess.run(["git", "var", "GIT_" + role + "_IDENT"],
                                    env=environment, capture_output=True)
            if result.returncode or not safe(result.stdout.strip()):
                return False
        return True

    changed = False
    if not check and not safe_pair(env):
        pattern = r"^(user|author|committer)\.(name|email)$"
        try:
            scopes = ["--local"]
            # Git rejects --worktree in multi-worktree clones without this extension.
            if git("config", "--local", "--bool", "--get", "extensions.worktreeConfig",
                   optional=True) == b"true":
                scopes.append("--worktree")
            explicit = any(git("config", scope, "--includes", "--get-regexp", pattern,
                               optional=True) is not None for scope in scopes)
        except subprocess.CalledProcessError:
            raise SystemExit("Agent Home: хуки активны. Не удалось прочитать настройки авторства Git.")
        if not explicit:
            try:
                git("config", "--local", "user.name", "Project Bot")
                git("config", "--local", "user.email", "project-bot@example.invalid")
            except subprocess.CalledProcessError:
                raise SystemExit("Agent Home: хуки активны. Не удалось завершить запись авторства Git.")
            changed = True
    require(safe_pair(env) and safe_pair(os.environ),
            "хуки активны. Проверьте авторство перед коммитом. Явные настройки сохранены.")
    return changed


def main():
    require(sys.version_info >= (3, 9), "требуется Python 3.9+.")
    require(sys.argv[1:] in ([], ["--hooks-only"], ["--check"]), "неизвестный режим.")
    require(not any(os.environ.get(key) for key in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE")),
            "явное переопределение рабочего репозитория. Проверьте контекст.")
    require(git("rev-parse", "--is-inside-work-tree") == b"true", "нужен рабочий репозиторий.")
    require(git("config", "--get", "core.hooksPath", optional=True) is None,
            "уже задан core.hooksPath. Существующие хуки сохранены.")
    git("cat-file", "--batch-command")
    common = Path(os.fsdecode(git("rev-parse", "--path-format=absolute", "--git-common-dir")))
    hooks = common / "hooks"
    check_path(hooks, directory=True)
    lock = hooks / "agent-home-setup.lock"
    if sys.argv[1:] == ["--check"]:
        require(not os.path.lexists(lock), "установка занята.")
        reconcile(hooks, check=True)
        ensure_author(check=True)
        print("Agent Home: хуки, скрипты и авторство в порядке.")
        return
    hooks.mkdir(exist_ok=True)
    for _ in range(50):
        try:
            lock.mkdir()
            break
        except FileExistsError:
            time.sleep(0.1)
    else:
        raise SystemExit("Agent Home: установка занята. Повторите проверку позже.")
    try:
        changed = reconcile(hooks)
        if not sys.argv[1:]:
            changed |= ensure_author()
    finally:
        lock.rmdir()
    print("Agent Home: защита обновлена." if changed else "Agent Home: защита актуальна.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError):
        sys.exit("Agent Home: настройка не завершена. Проверьте Git, права и рабочую папку.")
