"""Offline integration tests using only throwaway Git repositories and invented data."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "privacy-review.py"
MARKER = "SYNTHETIC" + "CANARY987"
AUTHOR = {"NAME": "Project Bot", "EMAIL": "project-bot@example.invalid"}


class PrivacyReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        for role in ("AUTHOR", "COMMITTER"):
            for key, value in AUTHOR.items():
                self.env[f"GIT_{role}_{key}"] = value
        self.bash = "bash"
        if os.name == "nt":
            # A bare bash.exe can resolve to the Windows WSL launcher.
            git_dir = Path(self.git("--exec-path"))
            self.bash = next(p / "usr/bin/bash.exe" for p in git_dir.parents
                             if (p / "usr/bin/bash.exe").is_file())
        self.git("init", "-q", "--initial-branch=main")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env,
                                       stderr=subprocess.DEVNULL).decode().strip()

    def add(self, name, content):
        (self.repo / name).write_bytes(content.encode("utf-8"))
        self.git("add", "--", name)

    def commit(self, message="fixture"):
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def review(self, status, *args):
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", SCRIPT, *args],
                                cwd=self.repo, env=self.env, capture_output=True, encoding="utf-8")
        output = result.stdout + result.stderr
        self.assertNotIn(MARKER, output)
        self.assertNotIn(str(self.repo), output)
        self.assertEqual(result.returncode, status, output)
        if status == 0:
            self.assertEqual(output, "")
        return output

    def test_index_not_worktree(self):
        self.add("settings", "PASSWORD=" + MARKER)
        (self.repo / "settings").write_text("PASSWORD=")
        self.assertIn("settings · 1", self.review(1, "staged"))
        self.git("add", "settings")
        (self.repo / "settings").write_text("PASSWORD=" + MARKER)
        self.review(0, "staged")

    def test_deleted_next_commit_and_side_branch(self):
        self.add("readme", "safe")
        base = self.commit()
        self.git("switch", "-qc", "feature")
        self.add("settings", "BOT_TOKEN=" + MARKER)
        bad = self.commit()
        self.git("rm", "-q", "settings")
        tip = self.commit()
        self.review(0, "staged")
        self.git("switch", "-q", "main")
        self.review(0, "range", base)
        for args in (("range", base, tip), ("history",)):
            self.assertIn(bad[:12], self.review(1, *args))

    def test_mobile_source_and_templates(self):
        self.add("App.kt", "\n".join([
            "fun open(session" + ": MobileSession, secret" + ": Boolean) = Unit",
            "open(session" + " = session, secret" + " = true)",
            "val password" + " = hash(pin)",
            "val callback = session" + "::close",
        ]))
        self.add("App.swift", "\n".join([
            "func copy(secret" + ": Bool, session" + ": Session?) {}",
            "let password" + " = Array(pin.utf8)",
            'let address' + ' = apiRoot + "/import/sms"',
            'let address' + ' = "$API_ROOT/import/sms"',
            'copy(secret' + ': false, session' + ': session)',
        ]))
        self.add("App.ts", "function open(token" + ": string, apiKey" + ": Options) {}")
        for ext in ("json", "xcstrings"):
            self.add("Strings." + ext, '{\n  "ai.apiKey"' + ': {\n  },\n  "ai.tokens"' + ': [\n  ]\n}')
        self.add("Doc.md", "DELETE /admin/" + "users/:id\n- **Address" + ":** " + "\x60{{url}}\x60")
        self.review(0, "staged")
        self.commit()
        self.review(0, "history")

    def test_nested_assignments_and_literals(self):
        quoted = '"' + MARKER + '"'
        bad = [
            "val apiKey" + " = " + quoted,
            "val config = mapOf(token" + ": " + quoted + ")",
            'headers = mapOf("apiKey"' + ' to ' + quoted + ')',
            'val config = mapOf("token"' + ': ' + quoted + ')',
            "val password" + " = 123456",
            "val password" + " = " + quoted,
            "val secret" + ": String = " + quoted,
            "val token" + " = " + MARKER,
        ]
        self.add("App.kt", "\n".join(bad))
        self.add("data.yml", "token" + ": " + MARKER)
        self.add("data.json", '{"session"' + ': ' + quoted + '}')
        self.add("settings.ini", "password" + "=plainword")
        self.add("App.swift", 'var name' + ' = "Synthetic Person"')
        self.add("paths", "\n".join(prefix + MARKER for prefix in
                                    ("/" + "Users/", "/" + "home/", "C:" + "\\uSeRs\\")))
        report = self.review(1, "staged")
        for n in range(1, len(bad) + 1):
            self.assertIn(f"App.kt · {n}\n", report)
        for n in (1, 2, 3):
            self.assertIn(f"paths · {n}\n", report)
        for path in ("data.yml", "data.json", "settings.ini", "App.swift"):
            self.assertIn(path + " · 1\n", report)

    def test_only_added_lines_in_modified_files(self):
        self.git("config", "core.autocrlf", "false")
        old = "token" + "=" + MARKER + "\r\n"
        self.add("config", "a\r\n" + old + "b\r\nc\r\nd\r\n")
        base = self.commit()
        self.add("config", old + "b\r\nnew\r\nd\r\n")
        self.review(0, "staged")
        clean = self.commit()
        self.review(0, "range", base, clean)
        self.assertIn("config · 1", self.review(1, "history"))
        self.add("config", old + "b\r\nnew\r\nd\r\n" + old)
        (self.repo / "config").write_text("clean")
        report = self.review(1, "staged")
        self.assertIn("config · 5", report)
        self.assertNotIn("config · 1", report)
        introduced = self.commit()
        self.add("config", old + "b\r\nnew\r\nd\r\n")
        tip = self.commit()
        self.assertIn(introduced[:12], self.review(1, "range", base, tip))
        self.git("mv", "config", "renamed")
        self.assertIn("renamed · 1", self.review(1, "staged"))

    def test_old_sample_still_requires_review(self):
        sample = "API_KEY" + "=xy\n"
        self.add(".env.example", sample)
        self.commit()
        self.add(".env.example", sample + "PORT=8080\n")
        self.assertIn("заполненное поле", self.review(1, "staged"))

    def test_actual_identities_and_message(self):
        self.add("a", "ok")
        base = self.commit()
        self.env["GIT_AUTHOR_NAME"] = "Demo " + MARKER
        self.env["GIT_COMMITTER_EMAIL"] = MARKER + "@mail.invalid"
        self.assertIn("AUTHOR", self.review(1, "staged"))
        self.add("b", "ok")
        self.commit("note\n\n" + self.env["GIT_COMMITTER_EMAIL"])
        report = self.review(1, "range", base)
        for label in ("author", "committer", "сообщение"):
            self.assertIn(label, report)

    def test_short_values_in_env_example(self):
        for key in ("API_KEY", "DB_PASSWORD", "TELEGRAM_API_HASH", "SESSION_STRING",
                    "SECRET_KEY", "DATABASE_URL", "BOT_TOKEN"):
            with self.subTest(key=key):
                self.add(".env.example", "export " + key + "='xy' # demo\n")
                self.assertIn("заполненное поле", self.review(1, "staged"))

    def test_safe_examples(self):
        self.add(".env.example", "\n".join((
            "API_KEY=",
            "PASSWORD=''",
            "BOT_TOKEN" + "=$" + "{FROM_ENV}",
            "SECRET_KEY=test-only", "DB_PASSWORD=changeme",
            "SESSION_STRING=  # leave empty", "PUBLIC_KEY=" + "ssh-ed25519 AAAA",
        )))
        for kind in ("PUBLIC KEY", "RSA PUBLIC KEY", "CERTIFICATE"):
            self.add(kind + ".pem", "-----BEGIN " + kind + "-----\nDEMO\n-----END " + kind + "-----")
        self.add("demo", "Demo User <demo@example.org>\n" + "ssh-rsa AAAA")
        self.review(0, "staged")
        self.commit()
        self.review(0, "history")

    def test_personal_and_secret_patterns(self):
        values = [
            MARKER + "@mail.invalid", "/" + "home/" + MARKER + "/file",
            "+7 " + "(000) 000-00-00", "ул. " + MARKER + ", д. " + "42",
            "Примеров " + "Пример Примерович",
            "-----BEGIN " + "OPENSSH PRIVATE KEY-----", "123456789:" + MARKER * 3,
            "PuTTY-User-Key-File-" + "3: ssh-rsa",
            "ghp_" + MARKER * 3, "Cookie" + ": sid=" + MARKER,
            "postgres://demo:" + MARKER + "@localhost/db",
            '{"session_id"' + ': "' + MARKER + '"}',
        ]
        self.add("example.txt", "\n".join(values))
        report = self.review(1, "staged")
        for number in range(1, len(values) + 1):
            self.assertIn(f"example.txt · {number}\n", report)

    def test_paths_are_redacted(self):
        self.add(MARKER + "@mail.invalid", "ok")
        self.assertIn("имя файла", self.review(1, "staged"))

    def test_incomplete_history_or_wrong_parameters(self):
        self.add("data", "clean")
        self.commit()
        self.review(2, "range", MARKER)
        self.review(2, MARKER)
        (self.repo / ".git/shallow").write_text(self.git("rev-parse", "HEAD") + "\n")
        self.review(2, "history")

    def test_sensitive_files_and_binary(self):
        self.add(".env", "x")
        self.add("demo.session", "x")
        self.add("image.png", "\0")
        report = self.review(1, "staged")
        for name in (".env", "demo.session", "image.png"):
            self.assertIn(name, report)

    def test_public_material_does_not_hide_a_private_key(self):
        self.add("bundle.crt", "-----BEGIN CERTIFICATE-----\n-----END CERTIFICATE-----\n"
                 "-----BEGIN " + "PRIVATE KEY-----\n" + MARKER)
        self.assertIn("закрытый ключ", self.review(1, "staged"))

    def test_noreply_does_not_mask_personal_names(self):
        for role in ("AUTHOR", "COMMITTER"):
            self.env[f"GIT_{role}_NAME"] = "demo-bot"
            self.env[f"GIT_{role}_EMAIL"] = "demo-bot" + "@users." + "noreply.github.com"
        self.review(0, "staged")
        self.env["GIT_AUTHOR_NAME"] = "Demo " + MARKER
        self.assertIn("AUTHOR", self.review(1, "staged"))

    def test_tag_message(self):
        self.add("data", "ok")
        self.commit()
        self.git("tag", "-a", "v1", "-m", "API_KEY=" + MARKER)
        self.assertIn("аннотация", self.review(1, "history"))

    def test_rename_into_example(self):
        self.add("config", "DB_PASSWORD" + "=null")
        base = self.commit()
        self.git("mv", "config", ".env.example")
        self.assertIn("заполненное поле", self.review(1, "staged"))
        self.commit()
        self.assertIn("заполненное поле", self.review(1, "range", base))

    def run_git_check(self, command, success=True):
        if str(command[0]).endswith(".sh"):
            command = [self.bash, Path(command[0]).as_posix(), *command[1:]]
        result = subprocess.run(command, cwd=self.repo, env=self.env, capture_output=True, encoding="utf-8")
        output = result.stdout + result.stderr
        self.assertNotIn(MARKER, output)
        self.assertEqual(result.returncode == 0, success)
        return output

    def test_installed_hooks(self):
        self.add("file", "safe")
        self.commit()
        remote = self.repo / ".git" / "destination.git"
        self.git("init", "-q", "--bare", str(remote))
        self.git("remote", "add", "origin", remote.as_posix())
        self.run_git_check([ROOT / "scripts/install-privacy-hooks.sh"])
        self.git("push", "-q", "origin", "main")
        self.add(".env.example", "API_KEY=" + MARKER)
        report = self.run_git_check(["git", "commit", "-qm", "check"], False)
        self.assertIn("заполненное поле", report)
        self.add(".env.example", "API_KEY=")
        report = self.run_git_check(["git", "commit", "-qm", "PASSWORD=" + MARKER], False)
        self.assertIn("сообщение коммита", report)
        report = self.run_git_check(["git", "commit", "-qm", "check", "--author",
                                     "Demo User <demo@example.org>"], False)
        self.assertIn("авторство", report)
        self.commit()
        self.git("push", "-q", "origin", "main")
        # Simulate imported history that was created without local hooks.
        self.add("file", "API_KEY=" + MARKER)
        self.git("-c", "core.hooksPath=" + os.devnull, "commit", "-qm", "import")
        self.add("file", "safe")
        self.commit()
        for dest in ("main", "new-branch"):
            report = self.run_git_check(["git", "push", "-q", "origin", "HEAD:" + dest], False)
            self.assertIn("секретное поле", report)

    def test_new_branch_uses_only_confirmed_published_history(self):
        # Seed an already published legacy finding before installing hooks.
        old = "token" + "=" + MARKER + "\n"
        self.add("config", old)
        self.commit()
        remote = self.repo / ".git" / "established.git"
        other = self.repo / ".git" / "new.git"
        for path in (remote, other):
            self.git("init", "-q", "--bare", "--initial-branch=main", path.as_posix())
        self.git("remote", "add", "origin", remote.as_posix())
        self.git("push", "-q", "origin", "main")
        self.run_git_check([ROOT / "scripts/install-privacy-hooks.sh"])
        self.add("config", old + "ok\n")
        self.commit()
        self.git("push", "-q", "origin", "HEAD:refs/heads/feature")
        self.git("push", "-q", "origin", "main")
        # A different push URL must never inherit the fetch server's clean range.
        self.git("remote", "set-url", "--push", "origin", other.as_posix())
        failed = self.run_git_check(["git", "push", "-q", "origin", "main"], False)
        self.assertIn("секретное поле", failed)
        self.git("remote", "set-url", "origin", other.as_posix())
        failed = self.run_git_check(["git", "push", "-q", "origin", "main"], False)
        self.assertIn("секретное поле", failed)
        self.assertEqual(self.git("--git-dir", other.as_posix(), "branch", "--list"), "")
        # A new branch on a populated server must still check intermediate commits.
        self.git("remote", "add", "known", remote.as_posix())
        self.add("config", old + "ok\n" + old)
        self.git("-c", "core.hooksPath=" + os.devnull, "commit", "-qm", "import")
        self.add("config", old + "ok\n")
        self.commit()
        failed = self.run_git_check(["git", "push", "-q", "known", "HEAD:refs/heads/another"], False)
        self.assertIn("config · 3", failed)
        self.assertNotIn("config · 1", failed)

    def test_existing_hook_is_preserved(self):
        hook = self.repo / ".git/hooks/pre-push"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(MARKER)
        self.run_git_check([ROOT / "scripts/install-privacy-hooks.sh"], False)
        self.assertEqual(hook.read_text(), MARKER)
        self.assertFalse((hook.parent / "pre-commit").exists())

    def test_worktree_report(self):
        script = ROOT / "scripts/worktree.sh"
        self.add("file", "safe")
        self.commit()
        report = self.run_git_check([script, "new", "example"])
        self.assertNotIn(str(self.repo), report)
        tree = self.repo / ".agents/worktrees/example"
        self.git("-C", str(tree), "commit", "--allow-empty", "-qm", MARKER)
        (tree / MARKER).write_text("safe")
        (self.repo / MARKER).write_text("safe")
        report = self.run_git_check([script, "check"])
        self.assertNotIn(str(self.repo), report)
        self.assertIn("ПЕРЕСЕЧЕНИЕ", report)
        self.assertIn("agent/example", report)
        self.run_git_check([script, "remove", "example"], False)
        (tree / MARKER).unlink()
        self.run_git_check([script, "remove", "example"], False)
        self.assertTrue(tree.exists())

    def test_ignore_template(self):
        self.add(".gitignore", (ROOT / "templates/privacy/gitignore").read_text())
        for path in (".env", "api/.env.production", "demo.session", "id_rsa", "tls.key"):
            self.git("check-ignore", path)
        for path in ("api/.env.example", "tls.crt", "id_rsa.pub"):
            with self.assertRaises(subprocess.CalledProcessError):
                self.git("check-ignore", path)


if __name__ == "__main__":
    unittest.main()
