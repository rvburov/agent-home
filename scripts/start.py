"""Small local launcher copied outside the clone by bootstrap.py."""
import json
from pathlib import Path
import stat
import subprocess
import sys

HOME = Path.home()
STATE = HOME / ".agent-home"
LOCATION = STATE / "location.json"


def plain(path, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    return expected(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def identity(root):
    # Moves on the same volume preserve both directory IDs. A copied clone,
    # even one with the same remote URL and contents, has different IDs.
    if not root.is_absolute() or root.resolve() != root:
        raise ValueError
    ids = []
    for folder in (root, root / ".git"):
        if not plain(folder, True):
            raise ValueError
        info = folder.stat()
        if not info.st_ino:
            raise ValueError
        ids.extend([info.st_dev, info.st_ino])
    return ids


def validate(root):
    if not plain(root / "scripts", True):
        raise ValueError
    for name in ("AGENTS.md", "scripts/bootstrap.py", "scripts/start.py", "scripts/doctor.py",
                 "scripts/ensure-privacy.py", "scripts/privacy-review.py"):
        if not plain(root / name):
            raise ValueError


def candidates(old):
    # Bounded local search. Do not walk unrelated project trees or follow links.
    bases = [old.parent, HOME / "dev", HOME / "Development", HOME / "Projects",
             HOME / "Documents", HOME / "source", HOME]
    if old.parent.parent != HOME and HOME in old.parent.parents:
        bases.append(old.parent.parent)
    for base in dict.fromkeys(bases):
        try:
            if not plain(base, True) or base.resolve() != base:
                continue
            yield base / old.name
            yield base / "agent-home"
            for i, child in enumerate(base.iterdir()):
                if i >= 1024:
                    raise ValueError
                if child.name.startswith(".") or not plain(child, True):
                    continue
                yield child
                if base != HOME:
                    yield child / old.name
                    yield child / "agent-home"
        except (FileNotFoundError, NotADirectoryError, PermissionError):
            continue


def locate():
    if not plain(STATE, True) or not plain(LOCATION):
        raise ValueError
    config = json.loads(LOCATION.read_text(encoding="utf-8"))
    old = Path(config["root"])
    if not old.is_absolute() or not isinstance(config["identity"], list):
        raise ValueError

    def matches(path):
        try:
            return identity(path) == config["identity"]
        except (OSError, RuntimeError, ValueError):
            return False

    if matches(old):
        root = old
    else:
        found = {path for path in set(candidates(old)) if matches(path)}
        if len(found) != 1:
            raise ValueError
        root = found.pop()
    validate(root)
    return root


if __name__ == "__main__":
    try:
        trusted = locate()
        if sys.argv[1:] not in ([], ["--project"]):
            raise ValueError
        command = [sys.executable, "-I", "-X", "utf8", trusted / "scripts/bootstrap.py",
                   "sync", *sys.argv[1:]]
        sys.exit(subprocess.call(command))
    except (OSError, KeyError, TypeError, RuntimeError, ValueError):
        sys.exit("Agent Home: не удалось подтвердить единственную доверенную копию. "
                 "Уточните выбор и повторите установку из неё.")
