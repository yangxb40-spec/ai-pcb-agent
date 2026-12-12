"""Synthetic repositories exercise the verification runner, not PCB software."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from scripts.verify_integration import git as runner_git

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify_integration.py"


class RunnerTests(unittest.TestCase):
    def exercise(self, conflict=False, failing=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo-\u4e2d\u6587"
            repo.mkdir()
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=repo, stderr=subprocess.STDOUT,
                                               encoding="utf-8", errors="replace").strip()
            git("init", "-b", "main")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")
            (repo / "tests").mkdir()
            (repo / "tests" / "test_sample.py").write_text("import unittest\nclass Sample(unittest.TestCase):\n    def test_sample(self): self.assertTrue(" + str(not failing) + ")\n")
            (repo / "shared.txt").write_text("base\n")
            git("add", "."); git("commit", "-m", "base")
            base = git("rev-parse", "HEAD")
            git("switch", "-c", "chatgpt")
            (repo / "shared.txt").write_text("chatgpt\n")
            git("commit", "-am", "chatgpt")
            chatgpt = git("rev-parse", "HEAD")
            git("switch", "-c", "gemini", base)
            (repo / ("shared.txt" if conflict else "gemini.txt")).write_text("gemini\n")
            git("add", "."); git("commit", "-m", "gemini")
            gemini = git("rev-parse", "HEAD")
            git("switch", "main")
            (repo / "local.txt").write_text("keep me")
            out = root / "evidence"
            result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(repo), "--base", base, "--chatgpt", chatgpt, "--gemini", gemini, "--unit-only", "--out", str(out)], capture_output=True)
            report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(result.returncode, 2 if conflict else 1 if failing else 0,
                             result.stderr.decode("utf-8", errors="replace"))
            self.assertEqual(git("rev-parse", "HEAD"), base)
            self.assertEqual((repo / "local.txt").read_text(encoding="utf-8"), "keep me")
            self.assertEqual(git("worktree", "list", "--porcelain").count("worktree "), 1)
            self.assertFalse(report["production_ready"])
            self.assertFalse(report["all_checks_exit_zero"])
            self.assertIn("summary.json", json.loads((out / "manifest.json").read_text(encoding="utf-8")))
            if conflict:
                self.assertNotEqual(report["steps"]["merge"], 0)
                self.assertNotIn("unittest", report["steps"])
            else:
                self.assertEqual(report["steps"]["unittest"], int(failing))
                with zipfile.ZipFile(out / "integrated-source.zip") as z:
                    self.assertIn("gemini.txt", z.namelist())
                self.assertIn("Ran 1 test", (out / "test_output.txt").read_text(encoding="utf-8"))

    def test_git_machine_output_has_explicit_utf8_encoding(self):
        with patch("scripts.verify_integration.subprocess.check_output", return_value="\u4e2d\u6587\n") as call:
            self.assertEqual(runner_git(Path("."), "ls-files"), "\u4e2d\u6587")
        call.assert_called_once_with(["git", "ls-files"], cwd=Path("."), encoding="utf-8")

    def test_success(self):
        self.exercise()

    def test_conflict(self):
        self.exercise(conflict=True)

    def test_failed_suite(self):
        self.exercise(failing=True)


if __name__ == "__main__":
    unittest.main()
