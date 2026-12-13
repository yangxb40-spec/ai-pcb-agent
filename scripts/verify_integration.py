"""Verify pinned PR integration in a detached worktree; never push or merge main."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

BASE = "ceb43e966ba3b247bdcaa177e01bcfe8fe4fb64a"
CHATGPT = "67c37ef44000477ebfc65724bc0d4ab792fd7e84"
GEMINI = "0298fd139497bc0f2741ff337a9c6968fe1dfbef"


def run(args, cwd, log, timeout=300):
    """Preserve raw output; only direct Python children get a UTF-8 stdio contract."""
    python_child = Path(args[0]).resolve() == Path(sys.executable).resolve()
    env = None
    if python_child:
        env = dict(__import__("os").environ)
        env["PYTHONIOENCODING"] = "utf-8"
    try:
        p = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, env=env)
        code, output = p.returncode, p.stdout
    except subprocess.TimeoutExpired as exc:
        code, output = 124, (exc.stdout or b"") + b"\nTIMEOUT\n"
    log.write_bytes(output)
    try:
        text = output.decode("utf-8")
        decode_errors = False
    except UnicodeDecodeError:
        text = output.decode("utf-8", errors="replace")
        decode_errors = True
    view = log.with_name(log.name + ".utf8")
    if decode_errors:
        text = ("UTF-8 VIEW WITH REPLACEMENTS; authoritative bytes are in "
                + log.name + "\n" + text)
    view.write_text(text, encoding="utf-8", newline="\n")
    metadata = {
        "raw_file": log.name,
        "raw_sha256": hashlib.sha256(output).hexdigest(),
        "utf8_view": view.name,
        "python_stdio_contract": python_child,
        "encoding": "utf-8" if python_child else "unspecified",
        "decode_errors": decode_errors,
        "exit_code": code,
    }
    log.with_name(log.name + ".encoding.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return code


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, encoding="utf-8").strip()


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=Path.cwd())
    p.add_argument("--base", default=BASE)
    p.add_argument("--chatgpt", default=CHATGPT)
    p.add_argument("--gemini", default=GEMINI)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--unit-only", action="store_true")
    p.add_argument("--project-dir", type=Path)
    p.add_argument("--schematic", type=Path)
    p.add_argument("--pcb", type=Path)
    p.add_argument("--cli", type=Path)
    a = p.parse_args()
    repo, out = a.repo.resolve(), a.out.resolve()
    if a.unit_only and any((a.project_dir, a.schematic, a.pcb, a.cli)):
        p.error("--unit-only cannot be combined with KiCad arguments")
    if not a.unit_only and not all((a.project_dir, a.schematic, a.pcb)):
        p.error("Supply a trusted project directory, schematic and PCB, or --unit-only")
    for ref in (a.base, a.chatgpt, a.gemini):
        if not re.fullmatch(r"[0-9a-f]{40}", ref):
            p.error("All revisions must be full lowercase commit SHAs")
    out.mkdir(parents=True, exist_ok=False)
    report = {"base": a.base, "chatgpt": a.chatgpt, "gemini": a.gemini,
              "python": sys.version, "tree": None, "steps": {},
              "production_ready": False, "unit_only": a.unit_only}
    steps = report["steps"]
    try:
        for ref in (a.base, a.chatgpt, a.gemini):
            if git(repo, "rev-parse", ref + "^{commit}") != ref:
                raise ValueError("Commit not found or not exact: " + ref)
        for ref in (a.chatgpt, a.gemini):
            git(repo, "merge-base", "--is-ancestor", a.base, ref)
        with tempfile.TemporaryDirectory(prefix="pcb-integration-") as tmp:
            work = Path(tmp) / "worktree"
            if run(["git", "worktree", "add", "--detach", str(work), a.chatgpt], repo,
                   out / "worktree.log") != 0:
                raise RuntimeError("Cannot create detached worktree")
            try:
                steps["merge"] = run(["git", "-c", "user.name=PCB Integration",
                                      "-c", "user.email=integration@example.invalid", "merge",
                                      "--no-commit", "--no-ff", a.gemini], work, out / "merge.log")
                if steps["merge"]:
                    raise RuntimeError("Integration merge failed; see merge.log")
                report["tree"] = git(work, "write-tree")
                steps["source_archive"] = run(["git", "archive", "--format=zip", "--output=" + str(out / "integrated-source.zip"), report["tree"]], work, out / "archive.log")
                if steps["source_archive"]:
                    raise RuntimeError("Cannot archive integration tree")
                (out / "source-tree.txt").write_text(git(work, "ls-files", "-s") + "\n", encoding="utf-8")
                steps["unittest"] = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                                        work, out / "test_output.txt")
                if steps["unittest"] or a.unit_only:
                    return int(bool(steps["unittest"]))
                project = a.project_dir.resolve(strict=True)
                if out.is_relative_to(project):
                    raise ValueError("Evidence directory must be outside project directory")
                for src, suffix in ((a.schematic, ".kicad_sch"), (a.pcb, ".kicad_pcb")):
                    if src.is_absolute() or src.suffix.lower() != suffix or not (project / src).resolve().is_relative_to(project) or not (project / src).is_file():
                        raise ValueError("Expected relative project file: " + str(src))
                if not project.is_dir() or any(f.is_symlink() for f in project.rglob("*")):
                    raise ValueError("Use a trusted saved project directory without symbolic links")
                workspace = Path(tmp) / "project-copy"
                shutil.copytree(project, workspace, ignore=shutil.ignore_patterns(".git", ".pcb-agent-run-*"))
                report["project_inputs_sha256"] = {f.relative_to(workspace).as_posix(): sha256(f)
                                                    for f in sorted(workspace.rglob("*")) if f.is_file()}
                cmd = [sys.executable, "-m", "pcb_agent.eda.kicad_cli", "--workspace", str(workspace)]
                if a.cli:
                    cmd += ["--cli", str(a.cli.resolve(strict=True))]
                for name, src in (("probe", None), ("erc", a.schematic), ("drc", a.pcb), ("netlist", a.schematic)):
                    steps[name] = run(cmd + [name] + ([str(src)] if src is not None else []), work, out / (name + ".log"))
                    if name == "probe" and steps[name]:
                        break
                for folder in workspace.glob(".pcb-agent-run-*"):
                    shutil.copytree(folder, out / "raw-reports" / folder.name)
                return int(any(steps.get(k, 2) != 0 for k in ("probe", "erc", "drc", "netlist")))
            finally:
                steps["cleanup"] = run(["git", "worktree", "remove", "--force", str(work)], repo, out / "cleanup.log")
                if steps["cleanup"]:
                    raise RuntimeError("Worktree cleanup failed; see cleanup.log")
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        report["blocker"] = str(exc)
        return 2
    finally:
        report["all_checks_exit_zero"] = not a.unit_only and not report.get("blocker") and all(steps.get(k, 2) == 0 for k in ("merge", "source_archive", "unittest", "probe", "erc", "drc", "netlist", "cleanup"))
        (out / "summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        manifest = {f.relative_to(out).as_posix(): sha256(f) for f in sorted(out.rglob("*")) if f.is_file()}
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(out / "summary.json")


if __name__ == "__main__":
    raise SystemExit(main())
