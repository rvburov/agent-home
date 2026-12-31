"""Exercise finish and removal only inside disposable local Git repositories."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/worktree.sh"


class CleanupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "project"
        self.repo.mkdir()
        self.path = self.repo / ".agents/worktrees/demo"
        self.remote = self.repo.parent / "remote.git"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Project Bot", GIT_COMMITTER_NAME="Project Bot",
                        GIT_AUTHOR_EMAIL="project-bot@example.invalid",
                        GIT_COMMITTER_EMAIL="project-bot@example.invalid")
        self.bash = "bash"
        if os.name == "nt":
            # A bare bash.exe can resolve to the Windows WSL launcher.
            git_dir = Path(self.git("--exec-path"))
            self.bash = next(p / "usr/bin/bash.exe" for p in git_dir.parents
                             if (p / "usr/bin/bash.exe").is_file())
        self.git("init", "-q", "--initial-branch=release/current")
        (self.repo / ".gitignore").write_text(".env\nbuild/\n__pycache__/\n")
        self.git("add", ".gitignore")
        self.git("commit", "-qm", "base")
        if os.name != "nt" and not shutil.which("lsof"):
            # Simulate a free folder on runners without lsof. The busy test uses real lsof.
            tool = self.repo.parent / "lsof"
            tool.write_text("#!/bin/sh\nexit 1\n")
            tool.chmod(0o700)
            self.env["PATH"] = str(tool.parent) + os.pathsep + self.env["PATH"]

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env,
                                       stderr=subprocess.DEVNULL).decode().strip()

    def command(self, *args, ok=True):
        result = subprocess.run([self.bash, SCRIPT.as_posix(), *args], cwd=self.repo, env=self.env,
                                encoding="utf-8", capture_output=True, timeout=45)
        output = result.stdout + result.stderr
        self.assertNotIn(str(self.repo), output)
        self.assertEqual(result.returncode == 0, ok, output)
        return output

    def setup_remote(self):
        self.git("init", "--bare", "-q", "--initial-branch=release/current", self.remote)
        self.git("remote", "add", "origin", self.remote.as_posix())
        self.git("push", "-q", "origin", "release/current")

    def code(self, side="local"):
        report = self.command("finish", "demo")
        return re.search(r"remove demo --" + side + r" ([a-f0-9]+)", report)[1]

    def test_custom_local_branch_and_confirmation(self):
        self.command("new", "demo")
        self.git("-C", self.path, "commit", "--allow-empty", "-qm", "change")
        self.command("finish", "demo", ok=False)
        self.command("merge", "demo")
        self.assertIn("КиБ", self.command("finish", "demo"))
        code = self.code()
        self.command("remove", "demo", ok=False)
        self.command("remove", "demo", "--local", "wrong", ok=False)
        self.assertTrue(self.path.is_dir())
        self.command("remove", "demo", "--local", code)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.git("branch", "--list", "agent/demo"), "")
        self.assertIn("нечего", self.command("finish", "demo"))

    def test_ambiguous_and_explicit_base(self):
        self.git("branch", "main")
        self.git("branch", "master")
        self.command("new", "demo", ok=False)
        self.command("--base", "absent", "new", "demo", ok=False)
        self.git("config", "agenthome.base", "main")
        self.assertIn("main", self.command("check"))
        self.command("--base", "release/current", "new", "demo")
        self.command("--base", "agent/demo", "finish", "demo", ok=False)
        self.assertIn("release/current", self.command("--base", "release/current", "finish", "demo"))

    def test_dirty_ignored_locked_and_changed(self):
        self.command("new", "demo")
        code = self.code()
        for name in ("unfinished", ".env", "build/.env"):
            f = self.path / name
            f.parent.mkdir(exist_ok=True)
            f.write_text("local")
            self.command("remove", "demo", "--local", code, ok=False)
            self.assertTrue(f.exists())
            f.unlink()
        self.git("worktree", "lock", self.path)
        self.command("remove", "demo", "--local", code, ok=False)
        self.git("worktree", "unlock", self.path)
        (self.path / "__pycache__").mkdir()
        (self.path / "__pycache__/demo.pyc").write_bytes(b"cache")
        self.command("remove", "demo", "--local", code, ok=False)
        code = self.code()
        self.git("-C", self.path, "commit", "--allow-empty", "-qm", "later")
        self.command("remove", "demo", "--local", code, ok=False)
        self.assertTrue(self.path.is_dir())

    @unittest.skipUnless(shutil.which("lsof"), "busy check needs lsof")
    def test_open_folder(self):
        self.command("new", "demo")
        with subprocess.Popen(["sleep", "30"], cwd=self.path) as child:
            try:
                self.assertIn("процесс", self.command("finish", "demo", ok=False))
            finally:
                child.terminate()

    def test_hidden_tracked_change(self):
        self.command("new", "demo")
        code = self.code()
        self.git("-C", self.path, "update-index", "--assume-unchanged", ".gitignore")
        (self.path / ".gitignore").write_text("local edit")
        self.command("remove", "demo", "--local", code, ok=False)
        self.assertTrue(self.path.is_dir())

    def test_remote_and_local_are_separate(self):
        self.setup_remote()
        self.command("new", "demo")
        self.git("push", "-q", "origin", "agent/demo")
        local = self.code()
        remote = self.code("remote")
        self.command("remove", "demo", "--remote", local, ok=False)
        self.assertIn("agent/demo", self.git("ls-remote", "--heads", "origin"))
        self.command("remove", "demo", "--remote", remote)
        self.assertNotIn("agent/demo", self.git("ls-remote", "--heads", "origin"))
        self.assertTrue(self.path.is_dir())
        self.command("remove", "demo", "--local", local, ok=False)
        self.command("remove", "demo", "--local", self.code())
        self.assertIn("release/current", self.git("ls-remote", "--heads", "origin"))

    def test_local_only_keeps_remote(self):
        self.setup_remote()
        self.command("new", "demo")
        self.git("push", "-q", "origin", "agent/demo")
        self.command("remove", "demo", "--local", self.code())
        self.assertIn("agent/demo", self.git("ls-remote", "--heads", "origin"))
        report = self.command("finish", "demo")
        self.assertNotIn("--local", report)
        self.assertIn("--remote", report)

    def test_offline_or_changed_remote(self):
        self.setup_remote()
        self.command("new", "demo")
        self.git("push", "-q", "origin", "agent/demo")
        code = self.code("remote")
        self.git("commit", "--allow-empty", "-qm", "elsewhere")
        self.git("push", "-q", "origin", "HEAD:agent/demo")
        self.command("remove", "demo", "--remote", code, ok=False)
        self.assertIn("agent/demo", self.git("ls-remote", "--heads", "origin"))
        self.remote.rename(self.remote.with_name("offline"))
        self.command("--base", "release/current", "finish", "demo", ok=False)
        self.assertTrue(self.path.exists())


if __name__ == "__main__":
    unittest.main()
