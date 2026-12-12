"""KiCad CLI adapter for trusted, saved local designs; no production release."""
import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

MAX_REPORT = 32 * 1024 * 1024
ALL_SEVERITIES = {"error", "warning", "exclusion"}


def discover_cli(explicit=None):
    value = explicit or os.getenv("KICAD_CLI")
    if value:
        path = Path(value).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError("KiCad CLI must be a file")
        return path
    found = shutil.which("kicad-cli")
    if found:
        return Path(found).resolve()
    local = os.getenv("LOCALAPPDATA")
    if local:
        path = Path(local) / "Programs/KiCad/10.0/bin/kicad-cli.exe"
        if path.is_file():
            return path.resolve()
    raise FileNotFoundError("Set KICAD_CLI or --cli to the executable")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_checks(kind, data):
    if not isinstance(data, dict) or not isinstance(data.get("kicad_version"), str) or not data["kicad_version"].strip():
        raise ValueError("Missing report metadata")
    groups = []
    if kind == "erc":
        sheets = data.get("sheets")
        if not isinstance(sheets, list) or not sheets:
            raise ValueError("Missing ERC sheets")
        for sheet in sheets:
            if not isinstance(sheet, dict):
                raise ValueError("Invalid ERC sheet")
            groups.append(("sheet", sheet.get("uuid_path"), sheet.get("violations")))
    elif kind == "drc":
        groups = [(key, None, data.get(key)) for key in ("violations", "unconnected_items", "schematic_parity")]
    else:
        raise ValueError("Unknown check kind")
    findings = []
    errors = warnings = excluded = 0
    for category, sheet, rows in groups:
        if not isinstance(rows, list):
            raise ValueError(f"Missing findings: {category}")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid finding")
            severity = row.get("severity")
            flag = row.get("excluded", False)
            if type(flag) is not bool or severity not in ("error", "warning", "exclusion"):
                raise ValueError("Unknown finding severity")
            findings.append({"category": category, "sheet": sheet, "finding": row})
            if flag or severity == "exclusion":
                excluded += 1
            elif severity == "error":
                errors += 1
            else:
                warnings += 1
    ignored = data.get("ignored_checks")
    if ignored is not None and not isinstance(ignored, list):
        raise ValueError("Invalid ignored_checks")
    included = data.get("included_severities")
    if included is not None:
        if (not isinstance(included, list)
                or any(not isinstance(s, str) or s not in ALL_SEVERITIES for s in included)
                or len(set(included)) != len(included)):
            raise ValueError("Invalid included_severities")
    return errors, warnings, excluded, ignored, findings, included


@dataclass
class RunReport:
    operation: str
    status: str = "tool_error"
    tool_version: str | None = None
    command: list | None = None
    exit_code: int | None = None
    input_file: str | None = None
    input_sha256: str | None = None
    input_sha256_after: str | None = None
    artifact: str | None = None
    artifact_sha256: str | None = None
    errors: int | None = None
    warnings: int | None = None
    excluded: int | None = None
    ignored_checks: list | None = None
    included_severities: list | None = None
    severity_coverage: str = "unknown"
    findings: list | None = None
    netlist_counts: dict | None = None
    diagnostic: str = ""
    stdout: str = ""
    stderr: str = ""
    provenance_scope: str = "root file only; dependent files and settings not attested"
    schematic_parity_requested: bool = False
    production_ready: bool = False


class KiCadCLIAdapter:
    def __init__(self, workspace, executable=None, timeout=120, runner=None):
        self.workspace = Path(workspace).resolve(strict=True)
        if not self.workspace.is_dir() or timeout <= 0:
            raise ValueError("Expected existing workspace and positive timeout")
        self.executable = discover_cli(executable)
        self.timeout = timeout
        self.runner = runner or subprocess.run

    def _call(self, args):
        return self.runner(args, cwd=self.workspace, shell=False, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=self.timeout)

    def probe(self):
        p = self._call([str(self.executable), "--version"])
        if p.returncode != 0 or not p.stdout.strip():
            raise ValueError("KiCad version probe failed")
        return p.stdout.strip()

    def status(self):
        return {"configured": True, "tool_version": self.probe(), "erc": "not_run", "drc": "not_run"}

    def generate(self, circuit):
        raise NotImplementedError("Circuit generation is not implemented")

    def _source(self, source, suffix):
        path = (self.workspace / Path(source)).resolve(strict=True)
        if not path.is_relative_to(self.workspace) or not path.is_file() or path.suffix.lower() != suffix:
            raise ValueError("Input must be a matching file within workspace")
        return path

    def run_erc(self, source):
        return self._run("erc", source)

    def run_drc(self, source, *, schematic_parity=False):
        return self._run("drc", source, schematic_parity=schematic_parity)

    def export_netlist(self, source):
        return self._run("netlist", source)

    def _run(self, operation, source, *, schematic_parity=False):
        r = RunReport(operation, schematic_parity_requested=schematic_parity)
        try:
            path = self._source(source, ".kicad_pcb" if operation == "drc" else ".kicad_sch")
            r.input_file = str(path)
            r.input_sha256 = digest(path)
            r.tool_version = self.probe()
            run_dir = Path(tempfile.mkdtemp(prefix=".pcb-agent-run-", dir=self.workspace))
            output = run_dir / ("netlist.xml" if operation == "netlist" else f"{operation}.json")
            if operation == "netlist":
                args = ["sch", "export", "netlist", "--format", "kicadxml"]
            else:
                args = ["sch" if operation == "erc" else "pcb", operation, "--format", "json", "--severity-all", "--exit-code-violations"]
            if operation == "drc" and schematic_parity:
                self._source(path.with_suffix(".kicad_sch"), ".kicad_sch")
                args.append("--schematic-parity")
            r.command = [str(self.executable), *args, "--output", str(output), str(path)]
            p = self._call(r.command)
            r.exit_code, r.stdout, r.stderr = p.returncode, p.stdout, p.stderr
            r.input_sha256_after = digest(path)
            if r.input_sha256 != r.input_sha256_after:
                raise ValueError("Root input changed during operation")
            if p.returncode not in ((0,) if operation == "netlist" else (0, 5)):
                raise ValueError(f"Unexpected KiCad exit code {p.returncode}")
            with output.open("rb") as stream:
                raw = stream.read(MAX_REPORT + 1)
            if not raw or len(raw) > MAX_REPORT:
                raise ValueError("Empty or oversized report")
            r.artifact = str(output)
            r.artifact_sha256 = hashlib.sha256(raw).hexdigest()
            if operation == "netlist":
                if b"\x00" in raw or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                    raise ValueError("Unsupported XML declaration or encoding")
                root = ET.fromstring(raw.decode("utf-8-sig"))
                if root.tag != "export" or root.find("components") is None or root.find("nets") is None:
                    raise ValueError("Unexpected netlist XML")
                r.netlist_counts = {"components": len(root.findall("./components/comp")), "nets": len(root.findall("./nets/net"))}
                r.status = "exported"
            else:
                (r.errors, r.warnings, r.excluded, r.ignored_checks,
                 r.findings, r.included_severities) = parse_checks(operation, json.loads(raw))
                if r.included_severities is not None:
                    r.severity_coverage = ("complete" if set(r.included_severities) == ALL_SEVERITIES
                                           else "partial")
                if p.returncode == 5 and not (r.errors or r.warnings or r.excluded):
                    raise ValueError("Violation exit code without findings")
                if r.errors or r.warnings:
                    r.status = "failed"
                elif (r.excluded or r.ignored_checks or r.ignored_checks is None
                      or r.severity_coverage != "complete"):
                    r.status = "review_required"
                else:
                    r.status = "passed"
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired, ET.ParseError, RecursionError) as exc:
            r.status = "tool_error"
            r.diagnostic = str(exc)
        return r


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--cli")
    parser.add_argument("--timeout", type=int, default=120)
    sub = parser.add_subparsers(dest="operation", required=True)
    sub.add_parser("probe")
    for operation in ("erc", "drc", "netlist"):
        sub.add_parser(operation).add_argument("source")
    args = parser.parse_args()
    try:
        adapter = KiCadCLIAdapter(args.workspace, args.cli, args.timeout)
        if args.operation == "probe":
            print(json.dumps(adapter.status(), indent=2))
            return 0
        result = {"erc": adapter.run_erc, "drc": adapter.run_drc, "netlist": adapter.export_netlist}[args.operation](args.source)
        print(json.dumps(asdict(result), indent=2))
        return 0 if result.status in ("passed", "exported") else 1 if result.status in ("failed", "review_required") else 2
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"status": "tool_error", "diagnostic": str(exc), "production_ready": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
