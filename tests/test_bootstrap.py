"""Run the launcher in fake user profiles without starting any agent."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Bootstrap(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("GIT_") and k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.source = self.home / "Development/Projects/agent-home"
        self.source.mkdir(parents=True)
        shutil.copytree(ROOT / "scripts", self.source / "scripts")
        shutil.copy(ROOT / "AGENTS.md", self.source)
        self.project = self.home / "demo project"
        self.project.mkdir()
        for repo in (self.source, self.project):
            subprocess.run(["git", "init", "--template=", "-q"], cwd=repo, env=self.env, check=True)
        self.state = self.home / ".agent-home"
        self.start = self.state / "start.py"
        self.codex = self.home / ".codex/AGENTS.md"
        self.codex.parent.mkdir()
        self.claude = self.home / ".claude/CLAUDE.md"

    def call(self, *args, ok=True):
        script = self.source / "scripts/bootstrap.py" if args and args[0] == "install" else self.start
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", script, *args], env=self.env,
                                cwd=self.project, capture_output=True, timeout=45)
        out = (result.stdout + result.stderr).decode("utf-8", "replace")
        self.assertNotIn("PRIVATE_MARKER", out)
        self.assertNotIn(str(self.home), out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(result.returncode == 0, ok, out)
        return out

    def test_move_new_client_and_project(self):
        original = b"PRIVATE_MARKER\r\n"
        self.codex.write_bytes(original)
        self.call("install")
        self.assertTrue(self.codex.read_bytes().startswith(original))
        self.assertFalse(self.claude.exists())
        self.assertEqual([p.read_bytes() for p in (self.state / "backups").iterdir()], [original])
        before = self.codex.stat().st_mtime_ns
        self.call("install")
        self.assertEqual(self.codex.stat().st_mtime_ns, before)
        dest = self.home / "Development/Projects-personal/agent-home"
        dest.parent.mkdir()
        self.source.rename(dest)
        self.claude.parent.mkdir()
        # The project must never supply the helper.
        (self.project / "scripts").mkdir()
        (self.project / "scripts/ensure-privacy.py").write_text("raise SystemExit(1)")
        self.call("--project")
        self.assertEqual(Path(json.loads((self.state / "location.json").read_bytes())["root"]), dest)
        self.assertIn("start.py", self.claude.read_text(encoding="utf-8"))
        self.assertEqual(self.codex.stat().st_mtime_ns, before)
        for hook in ("pre-commit", "commit-msg", "pre-push"):
            self.assertTrue((self.project / ".git/hooks" / hook).is_file())
        check = ("import runpy; d=runpy.run_path('scripts/doctor.py'); "
                 "assert all(d['reference'](p)[0] for p in d['clients']().values())")
        subprocess.run([sys.executable, "-I", "-c", check], cwd=dest, env=self.env, check=True)

    def test_copy_never_executes_or_replaces_trust(self):
        self.call("install")
        old = self.home / "archive/deep/unlisted/original"
        old.parent.mkdir(parents=True)
        self.source.rename(old)
        shutil.copytree(old, self.source)
        marker = self.project / "executed"
        (self.source / "scripts/bootstrap.py").write_text("open('executed','w').close()")
        self.call("--project", ok=False)
        self.assertFalse(marker.exists())
        shutil.copyfile(old / "scripts/bootstrap.py", self.source / "scripts/bootstrap.py")
        self.call("install", ok=False)
        self.call("install", "--replace")
        self.call()

    def test_override_and_registered_profiles(self):
        override = self.codex.with_name("AGENTS.override.md")
        override.write_text("PRIVATE_MARKER")
        self.state.mkdir()
        extra = {"client" + str(i): ".client" + str(i) + "/rules.md" for i in range(14)}
        (self.state / "agents.json").write_text(json.dumps(extra))
        for rel in extra.values():
            (self.home / rel).parent.mkdir()
        self.call("install")
        self.assertFalse(self.codex.exists())
        self.assertIn("start.py", override.read_text(encoding="utf-8"))
        self.assertFalse(any((self.home / rel).exists() for rel in extra.values()))
        self.call("install", "--registered")
        for rel in extra.values():
            self.assertEqual((self.home / rel).read_text(encoding="utf-8").count("agent-home:begin"), 1)

    def test_modified_block_and_launcher_preserved(self):
        self.call("install")
        modified = self.codex.read_bytes().replace(b"start.py", b"PRIVATE_MARKER")
        self.codex.write_bytes(modified)
        self.call(ok=False)
        self.assertEqual(self.codex.read_bytes(), modified)
        self.start.write_text("PRIVATE_MARKER")
        self.call("install", ok=False)
        self.assertEqual(self.start.read_text(), "PRIVATE_MARKER")

    @unittest.skipIf(os.name == "nt", "Windows symlink permissions vary")
    def test_shared_file_requires_explicit_choice(self):
        shared = self.home / "AGENTS.md"
        shared.write_text("PRIVATE_MARKER")
        self.codex.symlink_to(shared)
        self.call("install", ok=False)
        self.assertEqual(shared.read_text(), "PRIVATE_MARKER")
        self.call("install", "--shared")
        self.assertTrue(self.codex.is_symlink())
        self.assertIn("start.py", shared.read_text(encoding="utf-8"))

    def test_no_project_instructions_or_unknown_files_modified(self):
        self.state.mkdir()
        registry = {"demo": "demo project/AGENTS.md", "other": ".codex/settings.json"}
        (self.state / "agents.json").write_text(json.dumps(registry))
        self.call("install", "--registered", ok=False)
        self.assertFalse(any((self.home / rel).exists() for rel in registry.values()))
