"""Opt-in per-machine connection for agents with user-level Markdown instructions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
launcher = runpy.run_path(str(HERE / "start.py"))
HOME, STATE, LOCATION = (launcher[k] for k in ("HOME", "STATE", "LOCATION"))
plain = launcher["plain"]
START = STATE / "start.py"
BEGIN = "<!-- agent-home:begin -->"
END = "<!-- agent-home:end -->"
BLOCK = f"""{BEGIN}
## Подключение Agent Home

В начале сеанса в доверенном Git-проекте один раз запусти из него
локальный помощник. При смене проекта повтори запуск.
Linux и macOS — `python3 -I -X utf8 ~/.agent-home/start.py --project`.
Windows PowerShell — `py -3 -I -X utf8 "$HOME/.agent-home/start.py" --project`.
Если доступен только Python 3.9+ под именем python, используй python вместо
python3 или py -3. Вне Git запусти без --project. При запрете записи
не запускай помощник, сообщи о неполной проверке.
Бери путь к Agent Home из поля root локального ~/.agent-home/location.json
после успешного запуска. Прочитай AGENTS.md из этой копии, учитывай его
правила и отсчитывай ссылки от её корня. Этот путь заменяет прежние пути
к Agent Home. Не показывай локальные пути и настройки. При сбое сообщи
причину без значений. До проверки не коммить, не отправляй и не публикуй.
{END}"""


def require(ok, error):
    if not ok:
        raise ValueError(error)


def read(path):
    if not os.path.lexists(path):
        return None
    require(plain(path) and path.stat().st_nlink == 1, "unsafe")
    return path.read_bytes()


def save(path, data, before, backup=False):
    if before == data:
        return False
    if backup and before is not None:
        folder = STATE / "backups"
        folder.mkdir(exist_ok=True, mode=0o700)
        require(plain(folder, True), "backup")
        with tempfile.NamedTemporaryFile(dir=folder, suffix=".md", delete=False) as stream:
            stream.write(before)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            if before is not None:
                tmp.chmod(stat.S_IMODE(path.stat().st_mode))
            require(read(path) == before, "concurrent edit")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return True


def client_file(path, shared):
    require(path.is_absolute() and path.suffix.lower() == ".md", "format")
    if path.is_symlink():
        require(shared and path == HOME / ".codex/AGENTS.md"
                and path.resolve() == HOME / "AGENTS.md", "link")
        path = HOME / "AGENTS.md"
    require(path.is_relative_to(HOME) and path.resolve() == path
            and not path.is_relative_to(STATE) and not path.is_relative_to(ROOT), "location")
    for parent in path.parents:
        if parent == HOME:
            break
        require(not os.path.lexists(parent / ".git"), "project")
    if path == HOME / "AGENTS.md":
        require(shared, "shared")
    return path


def content(before):
    text = (before or b"").decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    block = BLOCK.replace("\n", newline)
    if BEGIN in text or END in text:
        require(text.count(BEGIN) == text.count(END) == 1 and block in text, "changed")
        return before
    # Keep any BOM and front matter at the beginning of the user's file.
    separator = "" if not text else (newline if text.endswith("\n") else newline * 2)
    return (text + separator + block + newline).encode("utf-8")


def connected(body):
    try:
        config = json.loads(read(LOCATION))
        return (body.count(BEGIN) == body.count(END) == 1 and BLOCK in body
                and hashlib.sha256(read(START)).hexdigest() == config["launcher"]
                and launcher["locate"]() == ROOT)
    except (ValueError, RuntimeError, KeyError, TypeError, OSError):
        return False


def sync_profiles(config):
    registry = runpy.run_path(str(HERE / "doctor.py"))["clients"](registered=config["registered"])
    ok = True
    active = 0
    for name, path in registry.items():
        if not path.parent.is_dir():
            print("[–]", name, "— профиль пока не найден")
            continue
        try:
            dest = client_file(path, config["shared"])
            before = read(dest)
            changed = save(dest, content(before), before, backup=True)
            active += 1
            print("[OK]", name, "— подключён" if changed else "— уже подключён")
        except (OSError, RuntimeError, ValueError):
            print("[!]", name, "— проверьте ссылку, права и блок инструкций. Файл не заменён.")
            ok = False
    if not active:
        print("[!] Нет подключённых профилей. Откройте клиент и повторите установку.")
    return ok and active > 0


def configure(args):
    initial = args.mode == "install"
    if initial:
        STATE.mkdir(exist_ok=True, mode=0o700)
    require(plain(STATE, True) and not os.path.lexists(STATE / ".git"), "state")
    launcher["validate"](ROOT)
    old = read(LOCATION)
    config = json.loads(old) if old is not None else {}
    previous = read(START)
    if old is not None:
        require(config["format"] == 1, "version")
        if config["identity"] != launcher["identity"](ROOT):
            require(initial and args.replace, "different clone")
    if previous is not None:
        require(hashlib.sha256(previous).hexdigest() == config["launcher"], "changed launcher")
    if initial:
        config.update(registered=args.registered, shared=args.shared)
    else:
        require(launcher["locate"]() == ROOT and previous is not None, "untrusted")
    data = (HERE / "start.py").read_bytes()
    config.update(format=1, root=str(ROOT), identity=launcher["identity"](ROOT),
                  launcher=hashlib.sha256(data).hexdigest())
    save(START, data, previous)
    save(LOCATION, json.dumps(config, sort_keys=True).encode(), old)
    profiles_ok = sync_profiles(config)
    if getattr(args, "project", False):
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", HERE / "ensure-privacy.py"])
        if result.returncode:
            return 1
    return 0 if profiles_ok else 1


def main():
    parser = argparse.ArgumentParser(description="Подключение Agent Home на этой машине")
    modes = parser.add_subparsers(dest="mode", required=True)
    install = modes.add_parser("install")
    install.add_argument("--registered", action="store_true", help="включить дополнительные профили")
    install.add_argument("--shared", action="store_true", help="разрешить изменения общего AGENTS.md")
    install.add_argument("--replace", action="store_true", help="явно выбрать другой доверенный клон")
    sync = modes.add_parser("sync")
    sync.add_argument("--project", action="store_true")
    return configure(parser.parse_args())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        sys.exit("Agent Home: проверьте доверенную основную копию, локальный профиль и права. "
                 "Для смены клона нужен явный выбор при установке.")
