#!/usr/bin/env python3
"""Local Git object review. Only a new branch may query the push target's HEAD."""

import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

MAX_BLOB = 8 * 1024 * 1024
NEUTRAL = {
    "Project Bot <project-bot@example.invalid>",
    "GitHub <noreply@github.com>",
    "github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>",
}
# Only a matching public login, never a full name paired with a masked address.
GITHUB_ALIAS = re.compile(r"([A-Za-z0-9-]+) <(?:\d+\+)?\1@users\.noreply\.github\.com>", re.I)
SERVICE = re.compile(r"\bnoreply@(?:anthropic\.com|github\.com|openai\.com)\b(?!\.)", re.I)
EXAMPLES = re.compile(r"(?:example\.(?:org|com|net|test|invalid)|localhost)$", re.I)
PLACEHOLDER = re.compile(
    r"(?:\$\{[A-Za-z_]\w*\}|\$[A-Za-z_]\w*|<[\w.-]+>|"
    r"change[_-]?me|replace[_-]?me|placeholder|dummy|example|test|not-a-real-secret|"
    r"(?:test|fake|dummy|example)[_-](?:only|password|secret|token|key|value|api[_-]?key)|"
    r"your[_-](?:api[_-]?key|token|password|secret)(?:[_-]here)?)", re.I)
SENSITIVE = re.compile(
    r"(?:^|_)pass$|password|passwd|passphrase|pwd$|secret|token|api[_-]?key|access[_-]?key|"
    r"(?:private|signing|auth|jwt|encryption|app)[_-]?key|api[_-]?hash|"
    r"cookie|session(?:[_-]?(?:id|string|data|key|file))?$|authorization$|telegram[_-]?api[_-]?id$|"
    r"(?:database|db|redis|postgres|mongo(?:db)?)[_-]?(?:url|uri|dsn)$|^dsn$", re.I)
# Consume only the key and separator so nested assignments remain visible.
ASSIGN = re.compile(r"""(?<![\w-])["']?([a-zA-Z_а-яА-ЯёЁ][\w.-]*)["']?\s*(?:=|:)\s*""")
KOTLIN_PAIR = re.compile(r"""["']([\w.-]+)["']\s+to\s+""")
VALUE = re.compile(r"""(?:"([^"]*)"|'([^']*)'|([^\s,;'"#]+))""")
SOURCE = {".kt", ".kts", ".swift", ".java", ".ts", ".tsx", ".js", ".jsx", ".mjs",
          ".cjs", ".py", ".go", ".rs", ".cs", ".dart", ".c", ".cpp", ".h", ".rb", ".php"}
REFERENCE = re.compile(r"\.?[A-Za-z_$][\w$]*(?:\??\.[\w$]+)*[?!]?(?:[)\]}]*|\(.*)")
TYPE_DEFAULT = re.compile(r"[\w.$?<>\[\], ]+=(?!=|>)\s*")
ADDRESS_TEMPLATE = re.compile(r"\$(?:[A-Za-z_]\w*|\{[A-Za-z_]\w*\})(?:/[\w.-]{1,15})+")
EMAIL = re.compile(r"(?<![\w.+%-])[\w.+%-]+@([\w-]+(?:\.[\w-]+)+)")
PATTERNS = {
    "закрытый ключ": r"-----BEGIN (?:[A-Z0-9 -]+ )?PRIVATE KEY(?: BLOCK)?-----|PuTTY-User-Key-File-\d+:",
    "токен Telegram": r"(?<!\d)\d{6,12}:[a-zA-Z0-9_-]{30,}(?![\w-])",
    "токен API": r"\b(?:gh[pousr]_[a-zA-Z0-9]{25,}|github_pat_[\w]{30,}|"
                 r"sk-(?:proj-)?[\w-]{20,}|AKIA[A-Z0-9]{16}|AIza[\w-]{30,}|xox[baprs]-[\w-]{15,})",
    "токен сессии": r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}",
    "личный путь": r"(?:/(?:home|Users)/|(?i:[a-z]:[\\/]+Users[\\/]+))(?![<$%{:])[^/\\\s]+",
    "телефон": r"(?<!\w)(?:\+\d|[78](?=[ -]?\(?\d{3}[ )-])|[78](?=\d{10}\b))"
               r"(?:[ ().-]*\d){7,14}(?!\d)",
    "ФИО в тексте": r"\b[А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+(?:вич|вна|ична)\b",
    "имя в профиле": r"""(?i:\b(?:name|имя|автор|author)["']?\s*[:=]\s*["']?)"""
                       r"(?!(?:Demo User|Project Bot)\b)[A-ZА-ЯЁ][a-zа-яё]+ [A-ZА-ЯЁ][a-zа-яё]+\b",
    "адрес": r"(?i)\b(?:ул\.|улица|проспект|пер\.)\s+[^,\n]{2,50},?\s+(?:д\.?\s*)?\d+"
             r"|\b\d{1,6} [\w .-]{2,45} (?:street|avenue|road|lane)\b",
}
PATTERNS = {label: re.compile(pattern) for label, pattern in PATTERNS.items()}
CREDENTIALS = re.compile(r"""://[^/:\s@]*:([^/\s@]+)@""")
PROFILE = re.compile(r"(?i)^(?:full[_-]?name|fio|фио|phone|telephone|address|street[_-]?address)$")
PUBLIC = re.compile(r"^(?:ssh-(?:rsa|ed25519) |ecdsa-sha2-\S+ |-----BEGIN (?:PUBLIC KEY|CERTIFICATE)-----)")
ENV_SAMPLE = re.compile(r"^(?:export\s+)?([\w.-]+)\s*=\s*(.*)$")


def placeholder(value):
    return not value or bool(PLACEHOLDER.fullmatch(value))


def is_public(key, value):
    return key.upper().endswith("PUBLIC_KEY") and PUBLIC.match(value)


def code_reference(value):
    # Do not exempt numeric PINs or long alphanumeric literals.
    if any(len(part) >= 16 and re.search("[0-9]", part) and re.search("[A-Za-z]", part)
           for part in re.findall(r"[\w$]+", value)):
        return False
    return value in ("(", "{", "[") or bool(REFERENCE.fullmatch(value))


def assignments(line, suffix):
    patterns = (ASSIGN, KOTLIN_PAIR) if suffix in (".kt", ".kts") else (ASSIGN,)
    for pattern in patterns:
        for key in pattern.finditer(line):
            start = key.end()
            if suffix in SOURCE and line[start - 1:start + 1] == "::":
                continue  # Kotlin bound method reference, not a field.
            value = VALUE.match(line, start)
            if value:
                yield key[1], value
            if suffix in SOURCE and key[0].rstrip().endswith(":"):
                typed = TYPE_DEFAULT.match(line, start)
                if typed:
                    default = VALUE.match(line, typed.end())
                    if default:
                        yield key[1], default


def kinds(line, sample=False, suffix=""):
    for label, pattern in PATTERNS.items():
        if pattern.search(line):
            yield label
    if any(not EXAMPLES.fullmatch(domain) for domain in EMAIL.findall(SERVICE.sub("", line))):
        yield "email"
    for token in re.findall(r"(?i)\b(?:Bearer|Basic)\s+([a-z0-9._~+/=-]{10,})", line):
        if not placeholder(token):
            yield "авторизация"
    for password in CREDENTIALS.findall(line):
        if not placeholder(password):
            yield "пароль в строке подключения"

    if sample:
        # Also catch short, malformed or quoted values, regardless of entropy.
        field = ENV_SAMPLE.match(line.strip())
        if field and SENSITIVE.search(field[1]):
            if field[2].startswith("#"):
                return
            value = re.split(r"\s+#", field[2].strip(), maxsplit=1)[0]
            if value[:1] in ("'", '"') and value[-1:] == value[:1] and len(value) >= 2:
                value = value[1:-1]
            if not placeholder(value.strip()) and not is_public(field[1], value):
                yield "заполненное поле .env.example"
            return

    for key, match in assignments(line, suffix):
        value = next(group for group in match.groups() if group is not None)
        if placeholder(value) or is_public(key, value):
            continue
        if match[3] and not sample:
            if value.startswith(("os.getenv(", "os.environ[", "process.env.")) or value in (
                    "None", "null", "undefined"):
                continue
            if suffix in SOURCE and code_reference(value):
                continue
            if suffix in (".json", ".xcstrings") and value in ("{", "["):
                continue
        if PROFILE.fullmatch(key) and value not in ("Demo User", "Demo Address"):
            if key.lower() == "address" and (
                ADDRESS_TEMPLATE.fullmatch(value)
                or (value == "**" and re.match(r"\s*\x60?\{\{\w+\}\}", line[match.end():]))
            ):
                continue
            yield "личные данные профиля"
        if SENSITIVE.search(key):
            yield "секретное поле или сессия"


def git(*args):
    return subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          check=True).stdout


def resolve(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip().decode("ascii")


def identity(raw):
    return raw.rsplit(b" ", 2)[0].decode("utf-8", "replace")


def safe_identity(raw):
    pair = identity(raw)
    return pair in NEUTRAL or bool(GITHUB_ALIAS.fullmatch(pair))


def read_blob(batch, oid):
    # Query size first so an oversized blob never has to pass through Python.
    for command in (b"info", b"contents"):
        batch.stdin.write(command + b" " + oid + b"\n")
        batch.stdin.flush()
        result, kind, size = batch.stdout.readline().split()
        if result != oid or kind != b"blob":
            raise ValueError
        if int(size) > MAX_BLOB:
            return None
    data = batch.stdout.read(int(size))
    if len(data) != int(size) or batch.stdout.read(1) != b"\n":
        raise ValueError
    return data


def published_head(remote):
    # A zero old OID means the destination ref is new, not necessarily the repo.
    # Never trust cached tracking refs to establish prior publication.
    try:
        result = subprocess.run(["git", "ls-remote", "--symref", "--", remote, "HEAD"],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=True)
        lines = result.stdout.splitlines()
        if len(lines) == 2 and re.fullmatch(rb"ref: refs/heads/\S+\tHEAD", lines[0]):
            match = re.fullmatch(rb"([a-f0-9]{40}|[a-f0-9]{64})\tHEAD", lines[1])
            if match:
                return resolve(match[1].decode("ascii"))
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def added_ranges(old, new):
    # Compare immutable blob IDs. No working-tree reads, path quoting or filters.
    patch = git("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--text",
                "--unified=0", "--inter-hunk-context=0", old.decode(), new.decode())
    hunks = re.finditer(rb"^@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,([0-9]+))? @@", patch, re.M)
    found = False
    for hunk in hunks:
        found = True
        start = int(hunk[1])
        yield range(start, start + int(hunk[2] or b"1"))
    if not found and old != new:
        raise ValueError


class Review:
    def __init__(self):
        self.failed = False
        self.seen = set()

    def report(self, label, location):
        self.failed = True
        print(f"{label} — {location}")

    def author(self, role, raw, location):
        if not safe_identity(raw):
            self.report("непроверенное авторство", f"{location} · {role}")

    def text(self, data, location, sample=False, suffix="", changes=None):
        current = next(changes, None) if changes is not None else None
        # Git counts LF only. Still check embedded CR and Unicode line separators.
        for number, line in enumerate(data.split("\n"), 1):
            if len(line.rstrip("\r")) > 65536:
                self.report("слишком длинная строка", f"{location} · {number}")
                continue
            if changes is not None:
                while current is not None and number >= current.stop:
                    current = next(changes, None)
                if current is None or number not in current:
                    continue
            labels = {label for part in line.splitlines() for label in kinds(part, sample, suffix)}
            for label in sorted(labels):
                self.report(label, f"{location} · {number}")

    def files(self, diff, location, batch, full=False):
        records = iter(diff.split(b"\0")[:-1])
        for index, record in enumerate(records, 1):
            _, mode, old, oid, status = record.split()
            path = next(records).decode("utf-8", "replace")
            if status == b"D":
                continue
            name = PurePosixPath(path).name.lower()
            sample = name == ".env.example" or name.endswith(".env.example")
            # --no-renames exposes new destinations as additions. Full reviews must
            # not reuse a previous partial review of the same blob.
            base = old if status == b"M" and not full and not sample else None
            key = (base, oid, path, mode)
            if key in self.seen:
                continue
            self.seen.add(key)
            if not re.fullmatch(r"[\w./ @+(),\[\]-]{1,180}", path) or any(kinds(path)):
                where = f"{location} · файл №{index}"
                self.report("проверьте имя файла", where)
            else:
                where = f"{location} · {path}"
            if ((name.endswith(".env") or name.startswith(".env.")) and not sample
                    or name.endswith((".session", ".session-journal", ".session-shm", ".session-wal", ".p12", ".pfx"))
                    or name in ("id_rsa", "id_ed25519", "id_ecdsa", "cookies.txt", "cookies.json", ".netrc")):
                self.report("файл с возможными секретами", where)
            if mode == b"160000":
                self.report("нужна проверка подмодуля", where)
                continue

            data = read_blob(batch, oid)
            if data is None:
                self.report("слишком большой файл", where)
                continue
            if b"\0" in data or data.startswith(b"version https://git-lfs.github.com/spec/"):
                self.report("требуется проверка бинарного файла или LFS", where)
                continue
            try:
                changes = added_ranges(base, oid) if base is not None else None
                self.text(data.decode("utf-8"), where, sample, PurePosixPath(name).suffix, changes)
            except UnicodeDecodeError:
                self.report("неизвестная кодировка", where)

    def commit(self, oid, batch, full):
        where = oid[:12]
        headers, message = git("cat-file", "commit", oid).split(b"\n\n", 1)
        for role in ("author", "committer"):
            self.author(role, next(line.split(b" ", 1)[1] for line in headers.splitlines()
                                   if line.startswith(role.encode() + b" ")), where)
        self.text(message.decode("utf-8", "replace"), f"{where} · сообщение")
        self.files(git("diff-tree", "--root", "-r", "-m", "--no-commit-id", "--raw",
                       "--no-renames", "--no-abbrev", "--ignore-submodules=none", "-z", oid), where, batch, full)

    def tags(self):
        for oid in git("for-each-ref", "--format=%(objectname)", "refs/tags").decode("ascii").splitlines():
            if git("cat-file", "-t", oid).strip() != b"tag":
                continue
            headers, message = git("cat-file", "tag", oid).split(b"\n\n", 1)
            for line in headers.splitlines():
                if line.startswith(b"tagger "):
                    self.author("tagger", line[7:], oid[:12])
                elif line.startswith(b"tag "):
                    self.text(line[4:].decode("utf-8", "replace"), f"{oid[:12]} · тег")
            self.text(message.decode("utf-8", "replace"), f"{oid[:12]} · аннотация")

    def outgoing(self, remote):
        # Git passes one local ref, local oid, remote ref and remote oid per line.
        refs = set()
        published = None
        for row in sys.stdin.buffer:
            _, tip, destination, base = row.decode("utf-8").split()
            if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", tip):
                raise ValueError
            if not tip.strip("0"):
                continue
            self.text(destination, "имя отправляемой ссылки")
            if not base.strip("0") and destination.startswith("refs/heads/"):
                if remote:
                    published = published_head(remote)
                    remote = None
                if published:
                    base = published
            if not base.strip("0") or destination.startswith("refs/tags/"):
                self.tags()
                refs.update(("--all", resolve(tip)))
            else:
                # Scan each update separately so one base cannot exclude another tip.
                yield [resolve(base) + ".." + resolve(tip)]
        if refs:
            yield sorted(refs)

    def run(self, args, batch):
        options = ("--raw", "--no-abbrev", "--no-renames", "--ignore-submodules=none", "-z")
        if args[:1] == ["message"] and len(args) == 2:
            self.text(Path(args[1]).read_text(encoding="utf-8"), "сообщение коммита")
            return
        if args == ["staged"]:
            for role in ("AUTHOR", "COMMITTER"):
                self.author(role, git("var", f"GIT_{role}_IDENT").strip(), "индекс")
            self.files(git("diff", "--cached", *options), "индекс", batch)
            return
        if git("rev-parse", "--is-shallow-repository").strip() != b"false":
            raise ValueError
        if args[:1] == ["push"] and len(args) in (1, 2):
            remote = args[1] if len(args) == 2 else None
            if remote and not re.fullmatch(r"[A-Za-z0-9_.][A-Za-z0-9_.-]*", remote):
                raise ValueError
            for refs in self.outgoing(remote):
                self.commits(refs, batch)
            return
        if args == ["history"]:
            self.tags()
            refs = ["--all", resolve("HEAD")]
        elif args[:1] == ["range"] and len(args) in (2, 3):
            refs = [resolve(args[1]) + ".." + resolve(args[2] if len(args) == 3 else "HEAD")]
        else:
            raise ValueError
        self.commits(refs, batch)

    def commits(self, refs, batch):
        for oid in git("rev-list", *refs).decode("ascii").splitlines():
            self.commit(oid, batch, full="--all" in refs)


def main():
    if sys.argv[1:] in (["-h"], ["--help"]):
        print("privacy-review.py staged | range BASE [TIP] | history | message FILE | push")
        return 0
    os.environ.update(GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
                      GIT_TERMINAL_PROMPT="0")
    try:
        review = Review()
        with subprocess.Popen(["git", "cat-file", "--batch-command"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as batch:
            review.run(sys.argv[1:], batch)
            batch.stdin.close()
            if batch.wait():
                raise ValueError
        return int(review.failed)
    except (OSError, ValueError, StopIteration, subprocess.CalledProcessError):
        print("Проверка неполна — Git, история или аргументы. Публикация остановлена.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
