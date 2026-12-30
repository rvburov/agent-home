"""Local diagnostics. Never execute client commands or print user instructions."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "scripts/ensure-privacy.py"
RULES = ("AGENTS.md", "rules/automatic-setup.md", "rules/privacy-and-secrets.md",
         "rules/git-workflow.md", "skills/privacy-review/SKILL.md")


def clients(*, registered=True):
    home = Path.home()
    codex = Path(os.getenv("CODEX_HOME") or home / ".codex")
    override = codex / "AGENTS.override.md"
    claude = Path(os.getenv("CLAUDE_CONFIG_DIR") or home / ".claude")
    paths = {"codex": codex / "AGENTS.md", "claude": claude / "CLAUDE.md"}
    config = home / ".agent-home/agents.json"
    extra = {}
    if os.path.lexists(config):
        extra = json.loads(config.read_text(encoding="utf-8-sig"))
        if not isinstance(extra, dict):
            raise ValueError
        for name, entry in extra.items():
            if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
                raise ValueError
            if entry is None:
                paths.pop(name, None)
            elif isinstance(entry, str) and entry.strip() and "\0" not in entry:
                if registered:
                    paths[name] = home / Path(entry).expanduser()
                else:
                    paths.pop(name, None)
            else:
                raise ValueError
    if not paths:
        raise ValueError
    if "codex" not in extra and override.is_file() and override.read_bytes().strip():
        paths["codex"] = override
    return paths


def reference(path, allow_import=True):
    """Only report evidence of a reference, never infer client behaviour."""
    if not path.is_file():
        return False, "файл инструкций не найден"
    if path.resolve() == ROOT / "AGENTS.md":
        return True, "файл связан с AGENTS.md"
    body = path.read_text(encoding="utf-8-sig").replace("\\", "/")
    if "<!-- agent-home:begin -->" in body or "<!-- agent-home:end -->" in body:
        bootstrap = runpy.run_path(str(ROOT / "scripts/bootstrap.py"))
        if bootstrap["connected"](body):
            return True, "помощник связан с этой копией"
        return False, "проверьте локальное подключение Agent Home"
    for filename in ("AGENTS.md", "CLAUDE.md"):
        target = ROOT / filename
        if not target.is_file():
            continue
        names = [target.as_posix()]
        if target.is_relative_to(Path.home()):
            names.append("~/" + target.relative_to(Path.home()).as_posix())
        pattern = r"""(?:^|[\s@('"\x60<])(?:%s)(?=$|[\s'"\x60)>.,;])""" % "|".join(map(re.escape, names))
        if re.search(pattern, body, re.I if os.name == "nt" else 0):
            return True, "найден путь к " + filename
    # Some machines share one global entry point. Only follow explicit imports
    # of known home instructions. Never traverse arbitrary referenced files.
    if allow_import:
        for name in ("AGENTS.md", "CLAUDE.md"):
            global_file = Path.home() / name
            imports = {"@~/" + name, "@" + global_file.as_posix()}
            if global_file.parent == path.parent.parent:
                imports.add("@../" + name)
            if any(line.strip() in imports for line in body.splitlines()):
                ok, result = reference(global_file, False)
                return ok, "через общие инструкции — " + result
    if re.search(r"/agent-home/(?:AGENTS|CLAUDE)\.md\b", body, re.I):
        return False, "возможно, указан старый путь к Agent Home. Сверьте каталог с текущей копией"
    return False, "ссылка на эту копию не подтверждена"


def check_project(project):
    result = subprocess.run([sys.executable, "-I", "-X", "utf8", SETUP, "--check"],
                            cwd=project, capture_output=True, timeout=30)
    stream = result.stderr if result.returncode else result.stdout
    msg = stream.decode("utf-8", "replace").strip()
    if not msg.startswith("Agent Home: ") or "\n" in msg:
        return False, "проверка Git не завершена"
    return result.returncode == 0, msg.removeprefix("Agent Home: ")


def probe(base, name, prepare):
    folder = base / ("probe-" + name)
    if prepare:
        folder.mkdir()
        # No hooks from the machine's templates, no remote and no commits.
        subprocess.run(["git", "init", "-q", "--template="], cwd=folder,
                       capture_output=True, check=True, timeout=20)
        return True, "создан чистый проект"
    if folder.is_symlink() or not (folder / ".git").is_dir() or (folder / ".git").is_symlink():
        return False, "нет отдельного проверочного проекта"
    return check_project(folder)


def self_test():
    result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", "-m", "unittest",
                             "discover", "-s", "tests", "-p", "test_auto_setup.py"],
                            cwd=ROOT, capture_output=True, timeout=300)
    summary = result.stderr.decode("utf-8", "replace")
    count = re.search(r"Ran (\d+) tests?", summary)
    if result.returncode or not count or int(count[1]) == 0:
        return False, "ошибка автотестов, проверьте Git и Python"
    if "skipped=" in summary:
        return False, "часть тестов пропущена, проверьте доступность lsof на macOS"
    return True, "пройдено тестов — " + count[1]


def report(label, fn, *args):
    try:
        ok, message = fn(*args)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError):
        ok, message = False, "проверка недоступна, проверьте права и формат файла"
    print("[OK]" if ok else "[!]", label, "—", message, flush=True)
    return ok


def main():
    parser = argparse.ArgumentParser(description="Диагностика Agent Home без запуска агентов.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--prepare", type=Path, help="создать новую папку с проектами для агентов")
    group.add_argument("--verify", type=Path, help="проверить проекты после работы агентов")
    group.add_argument("--project", type=Path, help="проверить защиту в доверенном проекте")
    args = parser.parse_args()
    try:
        registry = clients()
    except (ValueError, OSError, RuntimeError):
        sys.exit("[!] Проверьте локальный список агентов и доступ к инструкциям.")
    if any(os.getenv(k) for k in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE")):
        sys.exit("[!] Уберите явное переопределение рабочего репозитория из окружения.")
    if not all((ROOT / p).is_file() for p in (*RULES, SETUP, "tests/test_auto_setup.py")):
        sys.exit("[!] Копия Agent Home неполная. Проверьте правила и скрипты.")
    print("[OK] Файлы общих правил доступны. Ссылка сама по себе не подтверждает запуск.")
    if args.prepare:
        try:
            args.prepare.mkdir(mode=0o700)
        except OSError:
            sys.exit("[!] Для проверки нужна новая папка в доступном каталоге.")
    ok = True
    for name, path in registry.items():
        ok &= report(name, reference, path)
        if args.prepare or args.verify:
            ok &= report("probe-" + name, probe, args.prepare or args.verify, name, bool(args.prepare))
    if args.project:
        ok &= report("Проект", check_project, args.project)
    if args.prepare:
        print("Откройте каждый проект только в соответствующем клиенте. Затем выполните --verify.")
    else:
        ok &= report("Защита Git во временных репозиториях", self_test)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
