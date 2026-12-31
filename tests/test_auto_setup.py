"""Start in isolated clones with no dependency on machine Git identities or services."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
NAMES = ("pre-commit", "commit-msg", "pre-push")
MARKER = "SYNTHETIC" + "LOCALONLY"


class AutoSetup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "Проект demo"
        self.project.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(self.root / "global-config"))
        self.git("init", "-q", "--initial-branch=trunk")
        self.git("config", "--global", "user.name", MARKER)
        self.git("config", "--global", "user.email", MARKER + "@mail.invalid")
        self.hooks = self.project / ".git/hooks"

    def run_at(self, args, cwd=None, ok=True):
        result = subprocess.run(args, cwd=cwd or self.project, env=self.env, capture_output=True,
                                timeout=60)
        output = (result.stdout + result.stderr).decode("utf-8", "replace")
        self.assertEqual(result.returncode == 0, ok, "unexpected exit status")
        return output

    def git(self, *args, **options):
        return self.run_at(["git", *args], **options).strip()

    def start(self, cwd=None, scripts=SCRIPTS, ok=True):
        report = self.run_at([sys.executable, "-I", "-X", "utf8", scripts / "ensure-privacy.py"],
                             cwd=cwd, ok=ok)
        self.assertNotIn(MARKER, report)
        self.assertNotIn(str(self.root), report)
        return report

    def test_first_run_repeat_repair_and_hooks(self):
        child = self.project / "sub folder"
        child.mkdir()
        self.start(child)
        self.assertEqual(self.git("config", "--local", "user.name"), "Project Bot")
        self.assertEqual(self.git("config", "--global", "user.name"), MARKER)
        self.assertEqual(self.git("status", "--porcelain"), "")
        files = [self.hooks / name for name in (*NAMES, "agent-home-review.py",
                                                "agent-home-python.sh", "agent-home-privacy.json")]
        times = [p.stat().st_mtime_ns for p in files]
        self.start()
        self.assertEqual([p.stat().st_mtime_ns for p in files], times)
        files[0].unlink()
        self.start()
        self.assertTrue(files[0].is_file())
        sample = self.project / ".env.example"
        sample.write_text("BOT_TOKEN=" + MARKER)
        self.git("add", ".env.example")
        rejected = self.git("commit", "-qm", "fixture", ok=False)
        self.assertNotIn(MARKER, rejected)
        self.assertIn(".env.example", rejected)
        sample.write_text("BOT_TOKEN=")
        self.git("add", ".env.example")
        rejected = self.git("commit", "-qm", "API_KEY=" + MARKER, ok=False)
        self.assertNotIn(MARKER, rejected)
        self.assertIn("сообщение", rejected)
        self.git("commit", "-qm", "fixture")
        self.assertEqual(self.git("log", "-1", "--format=%an"), "Project Bot")
        self.git("init", "--bare", "-q", self.root / "remote.git")
        self.git("remote", "add", "origin", (self.root / "remote.git").as_posix())
        self.git("push", "-q", "origin", "trunk")
        # Import a pair of commits created in a separate clone without the hooks.
        other = self.root / "incoming"
        self.git("clone", "-q", self.project.as_posix(), str(other))
        self.git("config", "user.name", "Project Bot", cwd=other)
        self.git("config", "user.email", "project-bot@example.invalid", cwd=other)
        for value in (MARKER, ""):
            (other / sample.name).write_text("BOT_TOKEN=" + value)
            self.git("commit", "-qam", "import", cwd=other)
        self.git("pull", "--ff-only", "-q", other.as_posix(), "trunk")
        failed = self.git("push", "-q", "origin", "trunk", ok=False)
        self.assertNotIn(MARKER, failed)
        self.assertIn(".env.example", failed)

    def test_pull_then_start_updates_only_owned_files(self):
        source = self.root / "source"
        source.mkdir()
        self.git("init", "-q", "--initial-branch=trunk", cwd=source)
        self.git("config", "user.name", "Project Bot", cwd=source)
        self.git("config", "user.email", "project-bot@example.invalid", cwd=source)
        for name in ("ensure-privacy.py", "privacy-review.py", "privacy-hook.sh", "run-python.sh"):
            shutil.copyfile(SCRIPTS / name, source / name)
        self.git("add", ".", cwd=source)
        self.git("commit", "-qm", "base", cwd=source)
        home = self.root / "Agent Home"
        self.git("clone", "-q", source.as_posix(), str(home))
        self.start(scripts=home)
        for name in ("privacy-hook.sh", "privacy-review.py"):
            with (source / name).open("ab") as stream:
                stream.write(b"\n# updated\n")
        self.git("commit", "-qam", "update", cwd=source)
        self.git("pull", "--ff-only", "-q", cwd=home)
        self.start(scripts=home)
        for name in (*NAMES, "agent-home-review.py"):
            self.assertTrue((self.hooks / name).read_bytes().endswith(b"# updated\n"))

    def test_conflict_preserves_settings_and_files(self):
        self.hooks.mkdir(exist_ok=True)
        foreign = self.hooks / "pre-push"
        foreign.write_text(MARKER)
        self.start(ok=False)
        self.assertEqual(foreign.read_text(), MARKER)
        self.assertFalse((self.hooks / NAMES[0]).exists())
        self.assertEqual(self.git("config", "user.name"), MARKER)
        foreign.unlink()
        self.git("config", "core.hooksPath", "custom-hooks")
        self.start(ok=False)
        self.assertFalse((self.project / "custom-hooks").exists())
        self.assertFalse((self.hooks / NAMES[0]).exists())

    def test_modified_managed_file_is_preserved(self):
        self.start()
        changed = self.hooks / "agent-home-review.py"
        changed.write_text(MARKER)
        self.start(ok=False)
        self.assertEqual(changed.read_text(), MARKER)

    def test_explicit_identity_preserved(self):
        self.git("config", "user.name", MARKER)
        self.start(ok=False)
        self.assertEqual(self.git("config", "--local", "user.name"), MARKER)
        self.assertTrue((self.hooks / "pre-commit").exists())
        self.git("config", "user.name", "demo-bot")
        self.git("config", "user.email", "demo-bot" + "@users." + "noreply.github.com")
        self.start()
        self.assertEqual(self.git("config", "user.name"), "demo-bot")

    def test_outside_worktree(self):
        self.start(cwd=self.root, ok=False)
        self.assertFalse((self.root / ".git").exists())

    def new_worktree(self):
        self.git("commit", "--allow-empty", "-qm", "base")
        other = self.root / "linked"
        self.git("worktree", "add", "-q", "-b", "agent/demo", other)
        return other

    def test_initial_setup_after_worktree_add(self):
        other = self.new_worktree()
        for folder in (other, self.project):
            self.start(folder)
            self.run_at([sys.executable, "-I", SCRIPTS / "ensure-privacy.py", "--check"], cwd=folder)
            self.assertEqual(self.git("config", "--local", "user.name", cwd=folder), "Project Bot")
        self.assertEqual(self.git("config", "--global", "user.name"), MARKER)
        self.git("config", "--local", "--get", "extensions.worktreeConfig", ok=False)

    def test_worktree_identity_preserved(self):
        other = self.new_worktree()
        self.git("config", "--local", "extensions.worktreeConfig", "true")
        self.git("config", "--worktree", "user.name", MARKER, cwd=other)
        self.assertIn("авторство", self.start(other, ok=False))
        self.git("config", "--local", "user.name", ok=False)
        self.start()
        self.assertEqual(self.git("config", "--worktree", "user.name", cwd=other), MARKER)
        self.start(other, ok=False)

    def test_author_config_failure_is_not_ignored(self):
        lock = self.project / ".git/config.lock"
        lock.write_text(MARKER)
        self.assertIn("запись авторства Git", self.start(ok=False))
        self.assertEqual(lock.read_text(), MARKER)

    def test_linked_worktree_and_busy_file(self):
        self.start()
        self.git("commit", "--allow-empty", "-qm", "base")
        folder = self.project / ".agents/worktrees/demo"
        self.git("worktree", "add", "-q", "-b", "agent/demo", folder)
        self.start(cwd=folder)
        self.git("commit", "--allow-empty", "-qm", "example", cwd=folder)
        self.git("merge", "--ff-only", "-q", "agent/demo")
        if os.name != "nt" and not shutil.which("lsof"):
            self.skipTest("lsof unavailable")
        call = [sys.executable, "-I", "-X", "utf8", SCRIPTS / "worktree_cleanup.py",
                "trunk", "finish", "demo"]
        with (folder / ".git").open("rb"):
            self.assertIn("процесс", self.run_at(call, ok=False))
        self.assertIn("--local", self.run_at(call))
        self.assertTrue(folder.is_dir())


if __name__ == "__main__":
    unittest.main()
