"""Fail-closed local workflow for the fixed R06 LED fixture, not a general designer."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from pcb_agent import led_template
from pcb_agent.eda.kicad_cli import KiCadCLIAdapter, RunReport
from pcb_agent.led_exports import inspect as inspect_exports
from pcb_agent.led_readback import read_project, validate_xml

PROJECT_FILES = ("indicator.kicad_sch", "indicator.kicad_pcb", "indicator.kicad_pro",
                 "sym-lib-table", "fp-lib-table")
EXPORTED_FILES = {
    "indicator.csv", "indicator.pdf", "indicator.svg", "indicator.step", "indicator.png",
    "pcb.pdf", "layout.png", "schematic.png", "drill/indicator.drl",
    "gerber/indicator-B_Cu.gbr", "gerber/indicator-B_Mask.gbr",
    "gerber/indicator-Edge_Cuts.gbr", "gerber/indicator-F_Cu.gbr",
    "gerber/indicator-F_Mask.gbr", "gerber/indicator-F_Paste.gbr",
    "gerber/indicator-F_Silkscreen.gbr", "gerber/indicator-job.gbrjob",
}
EXIT_CODES = {"PASS": 0, "FAIL": 1, "BLOCKED": 2, "TOOL_ERROR": 3, "REVIEW_REQUIRED": 4}


def fixed_spec():
    """Derive the admitted identity and nets from the existing template, without copying routes."""
    return {
        "schema": "r06-fixed-led/v1",
        "supply": {"nominal_v": 5.0, "min_v": 4.75, "max_v": 5.25},
        "ambient": {"min_c": 0, "max_c": 50},
        "application": "ordinary_status_indicator",
        "reverse_connection": "forbidden",
        "board": {"copper_layers": 2},
        "parts": {
            ref: {
                "mpn": part[0],
                "pins": {str(number): net for number, net in enumerate(part[-1], 1)},
            }
            for ref, part in led_template.PARTS.items()
        },
    }


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field: " + key)
        result[key] = value
    return result


def _match(expected, actual, path="spec"):
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            raise ValueError(path + " must be an object")
        missing = sorted(set(expected) - set(actual))
        unknown = sorted(set(actual) - set(expected))
        if missing or unknown:
            raise ValueError(f"{path} fields mismatch; missing={missing}, unknown={unknown}")
        for key in expected:
            _match(expected[key], actual[key], path + "." + key)
    elif isinstance(expected, str):
        if type(actual) is not str or actual != expected:
            raise ValueError(path + " is outside the admitted fixed fixture")
    elif isinstance(expected, (int, float)):
        if isinstance(actual, bool) or not isinstance(actual, (int, float)) or actual != expected:
            raise ValueError(path + " is outside the admitted fixed fixture")
    elif type(actual) is not type(expected) or actual != expected:
        raise ValueError(path + " is outside the admitted fixed fixture")


def load_spec(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("spec must be a small regular non-link file")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
    _match(fixed_spec(), data)
    return data


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _now():
    return datetime.now(timezone.utc).astimezone().isoformat()


class WorkflowFailure(Exception):
    def __init__(self, status, code, message, next_action):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.next_action = next_action


def _fail(status, code, message, next_action):
    raise WorkflowFailure(status, code, message, next_action)


def _regular_file(path, label):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        _fail("BLOCKED", "MISSING_OR_UNSAFE_INPUT", f"{label} is not a regular non-link file: {path}",
              "Provide the existing trusted local input explicitly")
    return path.resolve(strict=True)


def _prepare_output(path):
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise ValueError("output directory must be new and not a link")
    parent = path.parent.resolve(strict=True)
    output = parent / path.name
    output.mkdir(exist_ok=False)
    (output / "evidence" / "commands").mkdir(parents=True)
    (output / "project").mkdir()
    return output


def _dependency_paths(project, library, cli, renderer=None):
    paths = {"cli": cli}
    if renderer is not None:
        paths["renderer"] = renderer
    for name in PROJECT_FILES:
        paths["project/" + name] = project / name
    for part in led_template.PARTS.values():
        symbol_family, symbol_name = part[1].split(":")
        footprint_family, footprint_name = part[2].split(":")
        paths["library/symbols/" + symbol_family + ".kicad_sym"] = library / "symbols" / (symbol_family + ".kicad_sym")
        paths["library/footprints/" + footprint_name + ".kicad_mod"] = (
            library / "footprints" / (footprint_family + ".pretty") / (footprint_name + ".kicad_mod"))
        paths["library/models/" + footprint_name + ".step"] = (
            library / "3dmodels" / (footprint_family + ".3dshapes") / (footprint_name + ".step"))
    for table in ("sym-lib-table", "fp-lib-table"):
        paths["library/template/" + table] = library / "template" / table
    return paths


def _snapshot(project, library, cli, renderer=None):
    result = {}
    for label, path in _dependency_paths(project, library, cli, renderer).items():
        if path.is_symlink() or not path.is_file():
            _fail("BLOCKED", "DEPENDENCY_MISSING", "Required recorded dependency is missing: " + label,
                  "Restore the same trusted KiCad library/tool inputs")
        result[label] = sha256(path)
    return result


def _assert_same(before, project, library, cli, renderer=None):
    after = _snapshot(project, library, cli, renderer)
    changed = sorted(key for key in before if before[key] != after[key])
    if changed:
        _fail("TOOL_ERROR", "NATIVE_DEPENDENCY_CHANGED", "Recorded inputs changed: " + ", ".join(changed),
              "Discard the affected run and investigate the changed native dependency")


def _copy_project(source, destination):
    source = Path(source).resolve(strict=True)
    if not source.is_dir():
        _fail("FAIL", "PROJECT_REJECTED", "project directory is not a directory", "Supply the fixed fixture directory")
    for name in PROJECT_FILES:
        src = source / name
        if src.is_symlink() or not src.is_file():
            _fail("FAIL", "PROJECT_REJECTED", "Missing or linked project file: " + name,
                  "Supply all five native fixture files as regular files")
    destination.mkdir()
    for name in PROJECT_FILES:
        shutil.copyfile(source / name, destination / name)


def _record_step(result, name, status, **extra):
    row = {"status": status, "at": _now(), **extra}
    result["steps"][name] = row
    return row


def _save_report(result, name, report, evidence):
    data = asdict(report)
    artifact = report.artifact
    if artifact and Path(artifact).is_file():
        suffix = ".xml" if name == "netlist" else ".json"
        target = evidence / (name + suffix)
        shutil.copyfile(artifact, target)
        data["artifact"] = str(target)
    (evidence / (name + "-adapter.json")).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def _require_check(result, name, report, evidence, accepted):
    data = _save_report(result, name, report, evidence)
    if report.status == accepted:
        _record_step(result, name, "PASS", report=name + "-adapter.json")
        return
    status = ("FAIL" if report.status == "failed" else
              "REVIEW_REQUIRED" if report.status == "review_required" else "TOOL_ERROR")
    _record_step(result, name, report.status.upper(), report=name + "-adapter.json")
    _fail(status, "EDA_" + report.status.upper(), f"{name} returned {report.status}: {report.diagnostic}",
          "Inspect the preserved adapter and native report; do not export or claim success")


def _run_export(command, cwd, evidence, timeout):
    name = command[0]
    args = command[1]
    folder = evidence / "commands" / name
    folder.mkdir()
    started = _now()
    try:
        completed = subprocess.run(args, cwd=cwd, shell=False, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, timeout=timeout)
        code, stdout, stderr = completed.returncode, completed.stdout, completed.stderr
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        code = 124
        stdout = (exc.stdout or b"")
        stderr = (exc.stderr or b"") + b"\nTIMEOUT\n"
        timed_out = True
    (folder / "stdout").write_bytes(stdout)
    (folder / "stderr").write_bytes(stderr)
    record = {"cmd": args, "cwd": str(cwd), "timeout_s": timeout, "start": started,
              "end": _now(), "exit_code": code, "timed_out": timed_out,
              "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
              "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
              "stream_encoding": "raw bytes preserved", "production_ready": False}
    (folder / "run.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if code:
        _fail("TOOL_ERROR", "EXPORT_COMMAND_FAILED", f"{name} exited {code}; see {folder}",
              "Keep failed artifacts isolated and correct the concrete tool error before retrying")


def _exports(project, exports, cli, renderer, evidence, timeout):
    exports.mkdir()
    (exports / "gerber").mkdir()
    (exports / "drill").mkdir()
    sch, pcb = project / "indicator.kicad_sch", project / "indicator.kicad_pcb"
    commands = [
        ("export-bom", [str(cli), "sch", "export", "bom", "--fields", "Reference,Value,MPN,Footprint,Power,Tolerance,QUANTITY",
                        "--labels", "Reference,Value,MPN,Footprint,Power,Tolerance,QUANTITY", "--exclude-dnp",
                        "--output", str(exports / "indicator.csv"), str(sch)]),
        ("export-gerber", [str(cli), "pcb", "export", "gerbers", "--layers",
                           "F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.Silkscreen,Edge.Cuts", "--no-protel-ext",
                           "--output", str(exports / "gerber"), str(pcb)]),
        ("export-drill", [str(cli), "pcb", "export", "drill", "--excellon-units", "mm", "--format", "excellon",
                          "--output", str(exports / "drill"), str(pcb)]),
        ("export-schematic", [str(cli), "sch", "export", "pdf", "--exclude-pdf-property-popups",
                              "--output", str(exports / "indicator.pdf"), str(sch)]),
        ("export-pcb", [str(cli), "pcb", "export", "pdf", "--layers", "F.Silkscreen,F.Cu,B.Cu,Edge.Cuts",
                        "--mode-single", "--scale", "0", "--output", str(exports / "pcb.pdf"), str(pcb)]),
        ("export-svg", [str(cli), "pcb", "export", "svg", "--layers", "F.Silkscreen,F.Cu,B.Cu,Edge.Cuts",
                        "--mode-single", "--page-size-mode", "2", "--exclude-drawing-sheet",
                        "--output", str(exports / "indicator.svg"), str(pcb)]),
        ("export-step", [str(cli), "pcb", "export", "step", "--include-tracks", "--include-pads",
                         "--output", str(exports / "indicator.step"), str(pcb)]),
        ("export-render", [str(cli), "pcb", "render", "--width", "1440", "--height", "1000", "--quality", "high",
                           "--background", "opaque", "--rotate", "-30,0,18", "--zoom", "1.16",
                           "--use-board-stackup-colors", "--output", str(exports / "indicator.png"), str(pcb)]),
    ]
    for name, args in commands:
        _run_export((name, args), project, evidence, timeout)
    preview_commands = []
    if renderer is not None:
        preview_commands = [
            ("preview-schematic", [str(renderer), "-singlefile", "-scale-to", "1400", "-png", "indicator.pdf", "schematic"]),
            ("preview-layout", [str(renderer), "-singlefile", "-png", "-scale-to", "8400", "-x", "5640", "-y", "4540",
                                "-W", "1460", "-H", "920", "pcb.pdf", "layout"]),
        ]
    for name, args in preview_commands:
        _run_export((name, args), exports, evidence, timeout)
    expected = EXPORTED_FILES if renderer is not None else EXPORTED_FILES - {"schematic.png", "layout.png"}
    actual = {path.relative_to(exports).as_posix() for path in exports.rglob("*") if path.is_file()}
    if actual != expected:
        _fail("FAIL", "EXPORT_SET_MISMATCH", f"Expected {len(expected)} outputs, found {len(actual)}",
              "Inspect missing or unexpected export artifacts")
    inspection = inspect_exports(exports)
    for name in ("schematic.png", "layout.png") if renderer is not None else ():
        raw = (exports / name).read_bytes()
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or raw[-8:-4] != b"IEND":
            _fail("FAIL", "PREVIEW_READBACK_FAILED", name + " is not a complete PNG", "Regenerate the preview from its bound PDF")
    bindings = {}
    for name in sorted(expected):
        if name in ("indicator.csv", "indicator.pdf"):
            source = sch
            source_label = "project/indicator/indicator.kicad_sch"
        elif name == "schematic.png":
            source = exports / "indicator.pdf"
            source_label = "exports/indicator.pdf"
        elif name == "layout.png":
            source = exports / "pcb.pdf"
            source_label = "exports/pcb.pdf"
        else:
            source = pcb
            source_label = "project/indicator/indicator.kicad_pcb"
        command = ("preview-schematic" if name == "schematic.png" else
                   "preview-layout" if name == "layout.png" else
                   "export-bom" if name == "indicator.csv" else
                   "export-schematic" if name == "indicator.pdf" else
                   "export-gerber" if name.startswith("gerber/") else
                   "export-drill" if name.startswith("drill/") else
                   "export-svg" if name == "indicator.svg" else
                   "export-step" if name == "indicator.step" else
                   "export-render" if name == "indicator.png" else "export-pcb")
        bindings[name] = {"input": source_label, "input_sha256": sha256(source),
                          "output_sha256": sha256(exports / name),
                          "command": "evidence/commands/" + command + "/run.json"}
    (evidence / "output-bindings.json").write_text(
        json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (evidence / "export-inspection.json").write_text(
        json.dumps(inspection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return bindings


def run_workflow(spec_path, library, cli, output_dir, *, export=False, renderer=None,
                 project_dir=None, timeout=120, adapter_factory=KiCadCLIAdapter):
    output = _prepare_output(output_dir)
    evidence = output / "evidence"
    project = output / "project" / "indicator"
    result = {
        "schema": "r06-led-workflow-result/v1",
        "status": "RUNNING",
        "scope": "FIXED_DIGITAL_FIXTURE_ONLY",
        "started_at": _now(),
        "production_ready": False,
        "knowledge": {"status": "UNKNOWN", "gate": "G-KNOW",
                      "unknowns": ["minimum brightness acceptance", "physical assembly and harness",
                                   "finished-hole process tolerances", "thermal and optical measurements"]},
        "inputs": {"spec": str(spec_path), "export_requested": export},
        "steps": {},
        "diagnostics": [],
    }
    code = 0
    env_names = ("KICAD_CONFIG_HOME", "KICAD_DOCUMENTS_HOME", "KICAD10_FOOTPRINT_DIR",
                 "KICAD10_SYMBOL_DIR", "KICAD10_3DMODEL_DIR")
    old_env = {name: os.environ.get(name) for name in env_names}
    try:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 120:
            _fail("FAIL", "TIMEOUT_REJECTED", "KiCad timeout must be in (0, 120] seconds", "Use the approved timeout bound")
        spec = load_spec(spec_path)
        result["inputs"]["spec_sha256"] = sha256(spec_path)
        _record_step(result, "admission", "PASS", admitted_spec=spec)
        _record_step(result, "knowledge", "UNKNOWN", reason="Optical, physical and manufacturing acceptance remain unverified")
        library = Path(library)
        if library.is_symlink() or not library.is_dir():
            _fail("BLOCKED", "LIBRARY_REJECTED", "library must be a trusted non-link directory", "Select the installed KiCad share/kicad directory")
        library = library.resolve(strict=True)
        cli = _regular_file(cli, "KiCad CLI")
        renderer = _regular_file(renderer, "PDF preview renderer") if export and renderer is not None else None
        if project_dir:
            _copy_project(project_dir, project)
            _record_step(result, "generate", "PASS", mode="isolated_existing_project_copy")
        else:
            led_template.generate(library, project)
            _record_step(result, "generate", "PASS", mode="fixed_template")
        before = _snapshot(project, library, cli, renderer)
        result["inputs"]["native_sha256"] = before
        os.environ["KICAD_CONFIG_HOME"] = str(output / "config")
        os.environ["KICAD_DOCUMENTS_HOME"] = str(output / "config")
        os.environ["KICAD10_FOOTPRINT_DIR"] = str(library / "footprints")
        os.environ["KICAD10_SYMBOL_DIR"] = str(library / "symbols")
        os.environ["KICAD10_3DMODEL_DIR"] = str(library / "3dmodels")
        adapter = adapter_factory(project, cli, timeout=timeout)
        try:
            version = adapter.probe()
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            _fail("TOOL_ERROR", "TOOL_PROBE_FAILED", str(exc), "Restore the admitted KiCad CLI execution path")
        if version.strip() != "10.0.8":
            _fail("BLOCKED", "TOOL_VERSION_MISMATCH", "Expected KiCad 10.0.8, found " + version,
                  "Select the previously admitted KiCad tool")
        _record_step(result, "probe", "PASS", tool_version=version)
        for name, method, accepted in (
                ("erc", lambda: adapter.run_erc("indicator.kicad_sch"), "passed"),
                ("drc", lambda: adapter.run_drc("indicator.kicad_pcb", schematic_parity=True), "passed")):
            report = method()
            _assert_same(before, project, library, cli, renderer)
            _require_check(result, name, report, evidence, accepted)
        net = adapter.export_netlist("indicator.kicad_sch")
        _assert_same(before, project, library, cli, renderer)
        _require_check(result, "netlist", net, evidence, "exported")
        nets = validate_xml(evidence / "netlist.xml")
        (evidence / "xml-readback.json").write_text(json.dumps(nets, indent=2) + "\n", encoding="utf-8")
        _record_step(result, "xml", "PASS", networks=len(nets))
        readback = read_project(project)
        (evidence / "readback.json").write_text(json.dumps(readback, indent=2) + "\n", encoding="utf-8")
        _record_step(result, "readback", "PASS", outline_mm=readback["outline_mm"])
        _assert_same(before, project, library, cli, renderer)
        if export:
            bindings = _exports(project, output / "exports", cli, renderer, evidence, timeout)
            _record_step(result, "export", "PASS", outputs=len(bindings))
            _assert_same(before, project, library, cli, renderer)
            _record_step(result, "post_export_dependencies", "PASS")
        else:
            _record_step(result, "export", "NOT_REQUESTED")
        result["dependencies"] = {
            "scope": "Five native inputs, relevant symbol/footprint/model/template files, CLI and any renderer; not all system dependencies",
            "before": before, "after": _snapshot(project, library, cli, renderer),
            "configuration_after": {path.relative_to(output).as_posix(): sha256(path)
                                    for path in output.glob("config/**/*") if path.is_file()},
        }
        if export and renderer is None:
            _fail("BLOCKED", "DERIVED_PREVIEWS_BLOCKED",
                  "15 KiCad outputs passed readback; schematic.png and layout.png require an explicit trusted pdftoppm",
                  "Provide the existing trusted Poppler executable and rerun from the same verified native inputs")
        result["status"] = "PASS"
        result["stage_status"] = "DIGITAL_FIXTURE_PASS_NOT_FULL_STAGE_PASS"
    except WorkflowFailure as exc:
        result["status"] = exc.status
        result["diagnostics"].append({"code": exc.code, "message": exc.message,
                                      "next_action": exc.next_action})
        code = EXIT_CODES[exc.status]
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["status"] = "TOOL_ERROR"
        result["diagnostics"].append({"code": "TOOL_EXECUTION_FAILURE", "message": str(exc),
                                      "next_action": "Inspect the preserved command evidence and restore the failing tool"})
        code = EXIT_CODES["TOOL_ERROR"]
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        result["status"] = "FAIL"
        result["diagnostics"].append({"code": "INPUT_OR_VALIDATION_FAILURE", "message": str(exc),
                                      "next_action": "Correct the rejected input or inspect the preserved failed step"})
        code = EXIT_CODES["FAIL"]
    finally:
        for name, value in old_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        for folder in project.glob(".pcb-agent-run-*") if project.exists() else ():
            shutil.rmtree(folder)
        result["finished_at"] = _now()
        result["exit_code"] = code
        result["output_sha256"] = {
            path.relative_to(output).as_posix(): sha256(path)
            for path in sorted(output.rglob("*")) if path.is_file() and path.name != "result.json"
        }
        (output / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return code, result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True, help="exact fixed LED JSON specification")
    parser.add_argument("--library", type=Path, required=True, help="trusted installed share/kicad directory")
    parser.add_argument("--cli", type=Path, required=True, help="trusted KiCad 10.0.8 CLI")
    parser.add_argument("--output-dir", type=Path, required=True, help="new output directory; never overwritten")
    parser.add_argument("--project-dir", type=Path, help="optional existing fixed project copied for isolated verification")
    parser.add_argument("--export", action="store_true", help="export 17 outputs, or 15 with two derived previews BLOCKED")
    parser.add_argument("--pdftoppm", type=Path, help="optional trusted Poppler renderer for the two derived PNG previews")
    parser.add_argument("--timeout", type=float, default=120, help="per-tool timeout, at most 120 seconds")
    args = parser.parse_args(argv)
    try:
        code, result = run_workflow(args.spec, args.library, args.cli, args.output_dir,
                                    export=args.export, renderer=args.pdftoppm,
                                    project_dir=args.project_dir, timeout=args.timeout)
    except (OSError, ValueError) as exc:
        code, result = 1, {"status": "FAIL", "production_ready": False,
                           "diagnostics": [{"code": "OUTPUT_OR_INPUT_REJECTED", "message": str(exc)}]}
    print(json.dumps({"status": result["status"], "exit_code": code,
                      "result": str(args.output_dir / "result.json"),
                      "production_ready": False}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
