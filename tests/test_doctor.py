"""No real clients, configuration or network required."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCTOR = ROOT / "scripts/doctor.py"
INSTALL = ROOT / "scripts/ensure-privacy.py"


class Doctor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("GIT_") and k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.config = self.home / ".agent-home/agents.json"
        self.config.parent.mkdir()
        self.probes = self.home / "Demo projects"
        self.codex = self.home / ".codex/AGENTS.md"
        self.claude = self.home / ".claude/CLAUDE.md"
        self.codex.parent.mkdir()
        self.claude.parent.mkdir()
        self.codex.write_text(str(ROOT / "AGENTS.md"), encoding="utf-8")
        self.claude.write_text("@~/AGENTS.md\n", encoding="utf-8")
        (self.home / "AGENTS.md").write_text("@" + (ROOT / "AGENTS.md").as_posix(), encoding="utf-8")

    def call(self, *args, ok=True, script=DOCTOR, cwd=None):
        proc = subprocess.run([sys.executable, "-I", "-X", "utf8", script, *args], env=self.env,
                              cwd=cwd or self.home, capture_output=True, timeout=120)
        output = (proc.stdout + proc.stderr).decode("utf-8", "replace")
        self.assertNotIn("PRIVATE_MARKER", output)
        self.assertNotIn(str(self.home), output)
        self.assertNotIn("Traceback", output)
        self.assertEqual(proc.returncode == 0, ok, output)
        return output

    def test_six_agents_and_shared_import(self):
        agents = {"demo" + str(i): ".demo/instructions.md" for i in range(4)}
        self.config.write_text(json.dumps(agents))
        (self.home / ".demo").mkdir()
        (self.home / ".demo/instructions.md").write_text(
            "See " + (ROOT / "AGENTS.md").as_posix() + "\nPRIVATE_MARKER", encoding="utf-8")
        report = self.call("--prepare", self.probes)
        self.assertIn("[OK] claude", report)
        self.assertIn("[OK] codex", report)
        self.assertEqual(len(list(self.probes.iterdir())), 6)
        for name in agents:
            self.assertIn("[OK] " + name, report)
            self.assertTrue((self.probes / ("probe-" + name) / ".git").is_dir())
        self.call("--prepare", self.probes, ok=False)

    def test_stale_path_override_and_missing_client(self):
        override = self.codex.with_name("AGENTS.override.md")
        override.write_text("~/PRIVATE_MARKER/agent-home/AGENTS.md")
        self.claude.unlink()
        report = self.call("--prepare", self.probes, ok=False)
        self.assertIn("старый путь", report)
        self.assertIn("[!] claude", report)

    def test_invalid_registry_cannot_create_directories(self):
        for data in ('{"../PRIVATE_MARKER": "a"}', '{', '["PRIVATE_MARKER"]', '{"demo": 12}'):
            self.config.write_text(data)
            self.call("--prepare", self.probes, ok=False)
            self.assertFalse(self.probes.exists())

    def test_probe_is_independent_and_check_is_read_only(self):
        self.call("--prepare", self.probes)
        first = self.probes / "probe-claude"
        second = self.probes / "probe-codex"
        self.call(script=INSTALL, cwd=first)
        config = second / ".git/config"
        initial = config.read_bytes()
        report = self.call("--verify", self.probes, ok=False)
        self.assertIn("[OK] probe-claude", report)
        self.assertIn("[!] probe-codex", report)
        self.assertEqual(initial, config.read_bytes())
        self.assertFalse((second / ".git/hooks").exists())
        self.call(script=INSTALL, cwd=second)
        self.call("--check", script=INSTALL, cwd=second)
        hook = second / ".git/hooks/pre-push"
        hook.write_text("PRIVATE_MARKER")
        self.call("--check", script=INSTALL, cwd=second, ok=False)
        self.assertEqual(hook.read_text(), "PRIVATE_MARKER")

    def test_custom_profile_only_and_safe_author_check(self):
        self.config.write_text(json.dumps({"claude": None, "codex": None, "extra": "~/.codex/AGENTS.md"}))
        self.call("--prepare", self.probes)
        project = self.probes / "probe-extra"
        self.call("--hooks-only", script=INSTALL, cwd=project)
        self.call("--check", script=INSTALL, cwd=project, ok=False)
        self.call(script=INSTALL, cwd=project)
        self.call("--project", project)
