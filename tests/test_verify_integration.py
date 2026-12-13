"""Synthetic repositories exercise the verification runner, not PCB software."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from scripts.verify_integration import git as runner_git
from scripts.verify_integration import run as runner_run

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify_integration.py"


class RunnerTests(unittest.TestCase):
    def exercise(self, conflict=False, failing=False):
        # Synthetic repositories must not inherit ambient command-line Git config.
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ) as environment:
            for name in tuple(os.environ):
                if name.startswith("GIT_CONFIG_"):
                    del environment[name]
            root = Path(tmp)
            repo = root / "repo-中文"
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
                raw = (out / "test_output.txt").read_bytes()
                metadata = json.loads((out / "test_output.txt.encoding.json").read_text(encoding="utf-8"))
                self.assertTrue(metadata["python_stdio_contract"])
                self.assertEqual(metadata["encoding"], "utf-8")
                self.assertFalse(metadata["decode_errors"])
                self.assertEqual(metadata["raw_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertEqual((out / "test_output.txt.utf8").read_bytes(), raw)
                self.assertIn("Ran 1 test", raw.decode("utf-8"))

    def test_git_machine_output_has_explicit_utf8_encoding(self):
        with patch("scripts.verify_integration.subprocess.check_output", return_value="中文\n") as call:
            self.assertEqual(runner_git(Path("."), "ls-files"), "中文")
        call.assert_called_once_with(["git", "ls-files"], cwd=Path("."), encoding="utf-8")

    def test_python_encoding_is_process_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "python.log"
            original = os.environ.get("PYTHONIOENCODING")
            completed = subprocess.CompletedProcess([], 7, stdout="中文\n".encode())
            with patch("scripts.verify_integration.subprocess.run", return_value=completed) as call:
                self.assertEqual(runner_run([sys.executable, "-m", "unittest"], Path(tmp), log), 7)
            env = call.call_args.kwargs["env"]
            self.assertEqual(env["PYTHONIOENCODING"], "utf-8")
            self.assertEqual(os.environ.get("PYTHONIOENCODING"), original)
            self.assertEqual(log.read_bytes(), "中文\n".encode())

    def test_non_python_bytes_are_preserved_and_replacement_is_marked(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "tool.log"
            raw = "中文\n".encode("gbk")
            completed = subprocess.CompletedProcess([], 3, stdout=raw)
            with patch("scripts.verify_integration.subprocess.run", return_value=completed) as call:
                self.assertEqual(runner_run(["native-tool"], Path(tmp), log), 3)
            self.assertIsNone(call.call_args.kwargs["env"])
            self.assertEqual(log.read_bytes(), raw)
            metadata = json.loads((Path(str(log) + ".encoding.json")).read_text(encoding="utf-8"))
            self.assertFalse(metadata["python_stdio_contract"])
            self.assertEqual(metadata["encoding"], "unspecified")
            self.assertTrue(metadata["decode_errors"])
            self.assertTrue((Path(str(log) + ".utf8")).read_text(encoding="utf-8").startswith("UTF-8 VIEW WITH REPLACEMENTS"))

    def test_timeout_keeps_124_and_raw_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "timeout.log"
            error = subprocess.TimeoutExpired([sys.executable], 1, output=b"partial\n")
            with patch("scripts.verify_integration.subprocess.run", side_effect=error):
                self.assertEqual(runner_run([sys.executable, "-m", "unittest"], Path(tmp), log), 124)
            self.assertEqual(log.read_bytes(), b"partial\n\nTIMEOUT\n")
            metadata = json.loads(Path(str(log) + ".encoding.json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["exit_code"], 124)

    def test_success(self):
        self.exercise()

    def test_conflict(self):
        self.exercise(conflict=True)

    def test_failed_suite(self):
        self.exercise(failing=True)


if __name__ == "__main__":
    unittest.main()
