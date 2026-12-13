"""Fail-closed R07 dual-indicator workflow; deterministic by default, never implicitly AI."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess

from pcb_agent import led_workflow
from pcb_agent.design import native
from pcb_agent.design.candidate import candidate_sha256, deterministic_candidate
from pcb_agent.design.exports import inspect as inspect_exports
from pcb_agent.design.knowledge import PARTS
from pcb_agent.design.provider import (ModelAdmissionBlocked, UnavailableModelProvider,
                                       blocked_status, invoke_provider)
from pcb_agent.design.readback import read_project, validate_xml
from pcb_agent.design.requirements import parse_request
from pcb_agent.eda.kicad_cli import KiCadCLIAdapter
from pcb_agent.led_workflow import (EXIT_CODES, WorkflowFailure, _fail, _now, _record_step,
                                    _regular_file, _require_check, _run_export, _save_report, sha256)

PROJECT_FILES = tuple(native.NAME + suffix for suffix in (".kicad_sch", ".kicad_pcb", ".kicad_pro")) + ("sym-lib-table", "fp-lib-table")
EXPORTED_FILES = {
    native.NAME + ".csv", native.NAME + ".pdf", native.NAME + ".svg", native.NAME + ".step", native.NAME + ".png",
    "pcb.pdf", "layout.png", "schematic.png", "drill/" + native.NAME + ".drl",
    *(native.NAME + suffix for suffix in ("-B_Cu.gbr", "-B_Mask.gbr", "-Edge_Cuts.gbr", "-F_Cu.gbr",
                                          "-F_Mask.gbr", "-F_Paste.gbr", "-F_Silkscreen.gbr", "-job.gbrjob")),
}
EXPORTED_FILES = {"gerber/" + name if name.endswith((".gbr", ".gbrjob")) else name for name in EXPORTED_FILES}


def _dependency_paths(project, library, cli, candidate_path, renderer=None):
    paths = {"cli": cli, "candidate": candidate_path}
    if renderer is not None:
        paths["renderer"] = renderer
    for name in PROJECT_FILES:
        paths["project/" + name] = project / name
    for part in PARTS.values():
        symbol_family, _ = part["symbol"].split(":")
        footprint_family, footprint_name = part["footprint"].split(":")
        paths["library/symbols/" + symbol_family + ".kicad_sym"] = library / "symbols" / (symbol_family + ".kicad_sym")
        paths["library/footprints/" + footprint_name + ".kicad_mod"] = library / "footprints" / (footprint_family + ".pretty") / (footprint_name + ".kicad_mod")
        paths["library/models/" + footprint_name + ".step"] = library / "3dmodels" / (footprint_family + ".3dshapes") / (footprint_name + ".step")
    for table in ("sym-lib-table", "fp-lib-table"):
        paths["library/template/" + table] = library / "template" / table
    return paths


def _snapshot(project, library, cli, candidate_path, renderer=None):
    result = {}
    for label, path in _dependency_paths(project, library, cli, candidate_path, renderer).items():
        if path.is_symlink() or not path.is_file():
            _fail("BLOCKED", "DEPENDENCY_MISSING", "Required recorded dependency is missing: " + label,
                  "Restore the same admitted KiCad inputs and candidate")
        result[label] = sha256(path)
    return result


def _assert_same(before, project, library, cli, candidate_path, renderer=None):
    after = _snapshot(project, library, cli, candidate_path, renderer)
    changed = sorted(key for key in before if before[key] != after[key])
    if changed:
        _fail("TOOL_ERROR", "NATIVE_DEPENDENCY_CHANGED", "Recorded inputs changed: " + ", ".join(changed),
              "Discard this run and investigate the changed native dependency")


def _copy_project(source, destination):
    """Copy a candidate-bound native case without ever changing its source."""
    import shutil
    source = Path(source)
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Existing candidate project must be a regular non-link directory")
    for name in PROJECT_FILES:
        path = source / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Existing candidate project is missing a regular native input: " + name)
    destination.mkdir()
    for name in PROJECT_FILES:
        shutil.copyfile(source / name, destination / name)


def _exports(project, destination, library, candidate, cli, renderer, evidence, timeout):
    destination.mkdir()
    (destination / "gerber").mkdir()
    (destination / "drill").mkdir()
    sch, pcb = project / (native.NAME + ".kicad_sch"), project / (native.NAME + ".kicad_pcb")
    commands = [
        ("export-bom", [str(cli), "sch", "export", "bom", "--fields", "Reference,Value,MPN,Footprint,Power,Tolerance,QUANTITY",
                        "--labels", "Reference,Value,MPN,Footprint,Power,Tolerance,QUANTITY", "--exclude-dnp",
                        "--output", str(destination / (native.NAME + ".csv")), str(sch)]),
        ("export-gerber", [str(cli), "pcb", "export", "gerbers", "--layers", "F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.Silkscreen,Edge.Cuts",
                           "--no-protel-ext", "--output", str(destination / "gerber"), str(pcb)]),
        ("export-drill", [str(cli), "pcb", "export", "drill", "--excellon-units", "mm", "--format", "excellon",
                          "--output", str(destination / "drill"), str(pcb)]),
        ("export-schematic", [str(cli), "sch", "export", "pdf", "--exclude-pdf-property-popups",
                              "--output", str(destination / (native.NAME + ".pdf")), str(sch)]),
        ("export-pcb", [str(cli), "pcb", "export", "pdf", "--layers", "F.Silkscreen,F.Cu,B.Cu,Edge.Cuts",
                        "--mode-single", "--scale", "0", "--output", str(destination / "pcb.pdf"), str(pcb)]),
        ("export-svg", [str(cli), "pcb", "export", "svg", "--layers", "F.Silkscreen,F.Cu,B.Cu,Edge.Cuts",
                        "--mode-single", "--page-size-mode", "2", "--exclude-drawing-sheet",
                        "--output", str(destination / (native.NAME + ".svg")), str(pcb)]),
        ("export-step", [str(cli), "pcb", "export", "step", "--include-tracks", "--include-pads",
                         "--output", str(destination / (native.NAME + ".step")), str(pcb)]),
        ("export-render", [str(cli), "pcb", "render", "--width", "1440", "--height", "1000", "--quality", "high",
                           "--background", "opaque", "--rotate", "-30,0,18", "--zoom", "1.16",
                           "--use-board-stackup-colors", "--output", str(destination / (native.NAME + ".png")), str(pcb)]),
    ]
    for name, args in commands:
        _run_export((name, args), project, evidence, timeout)
    if renderer is not None:
        for name, args in (
            ("preview-schematic", [str(renderer), "-singlefile", "-scale-to", "1400", "-png", native.NAME + ".pdf", "schematic"]),
            ("preview-layout", [str(renderer), "-singlefile", "-png", "-scale-to", "8400", "-x", "5640", "-y", "4540",
                                "-W", "1460", "-H", "920", "pcb.pdf", "layout"]),
        ):
            _run_export((name, args), destination, evidence, timeout)
    expected = EXPORTED_FILES if renderer is not None else EXPORTED_FILES - {"schematic.png", "layout.png"}
    actual = {path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()}
    if actual != expected:
        _fail("FAIL", "EXPORT_SET_MISMATCH", f"Expected {len(expected)} outputs, found {len(actual)}",
              "Inspect missing or unexpected output files")
    inspection = inspect_exports(destination, candidate, library)
    for name in ("schematic.png", "layout.png") if renderer is not None else ():
        raw = (destination / name).read_bytes()
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or raw[-8:-4] != b"IEND":
            _fail("FAIL", "PREVIEW_READBACK_FAILED", name + " is incomplete", "Regenerate from the bound PDF")
    bindings = {}
    for name in sorted(expected):
        if name in (native.NAME + ".csv", native.NAME + ".pdf"):
            source, source_label = sch, "project/dual_indicator/" + native.NAME + ".kicad_sch"
        elif name == "schematic.png":
            source, source_label = destination / (native.NAME + ".pdf"), "exports/" + native.NAME + ".pdf"
        elif name == "layout.png":
            source, source_label = destination / "pcb.pdf", "exports/pcb.pdf"
        else:
            source, source_label = pcb, "project/dual_indicator/" + native.NAME + ".kicad_pcb"
        command = ("preview-schematic" if name == "schematic.png" else "preview-layout" if name == "layout.png" else
                   "export-bom" if name.endswith(".csv") else "export-schematic" if name == native.NAME + ".pdf" else
                   "export-gerber" if name.startswith("gerber/") else "export-drill" if name.startswith("drill/") else
                   "export-svg" if name.endswith(".svg") else "export-step" if name.endswith(".step") else
                   "export-render" if name == native.NAME + ".png" else "export-pcb")
        bindings[name] = {"input": source_label, "input_sha256": sha256(source), "output_sha256": sha256(destination / name),
                          "candidate_sha256": candidate_sha256(candidate), "command": "evidence/commands/" + command + "/run.json"}
    (evidence / "output-bindings.json").write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (evidence / "export-inspection.json").write_text(json.dumps(inspection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return bindings


def run_workflow(request_path, library, cli, output_dir, *, approve=False, export=False, renderer=None,
                 project_dir=None, timeout=120, adapter_factory=KiCadCLIAdapter, provider=None, model_authorized=False):
    output = led_workflow._prepare_output(output_dir)
    evidence = output / "evidence"
    project = output / "project" / native.NAME
    result = {"schema": "r07-dual-led-workflow/v1", "status": "RUNNING", "mode": "NOT_GENERATED",
              "scope": "DETERMINISTIC_LIMITED_EXPERIMENT_NOT_AI_CLOSURE", "started_at": _now(),
              "production_ready": False, "model": blocked_status(), "steps": {}, "diagnostics": [],
              "knowledge": {"status": "UNKNOWN", "gate": "G-KNOW",
                            "unknowns": ["minimum brightness acceptance", "physical thermal/optical verification",
                                         "finished holes, assembly and harness polarity"]},
              "inputs": {"request": str(request_path), "export_requested": export}}
    code = 0
    env_names = ("KICAD_CONFIG_HOME", "KICAD_DOCUMENTS_HOME", "KICAD10_FOOTPRINT_DIR", "KICAD10_SYMBOL_DIR", "KICAD10_3DMODEL_DIR")
    old_env = {name: os.environ.get(name) for name in env_names}
    candidate_path = output / "candidate.json"
    try:
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 120:
            _fail("FAIL", "TIMEOUT_REJECTED", "KiCad timeout must be in (0, 120] seconds", "Use the admitted timeout bound")
        request_path = _regular_file(request_path, "design request")
        if request_path.stat().st_size > 65536:
            raise ValueError("Design request exceeds 64 KiB")
        text = request_path.read_text(encoding="utf-8")
        request = parse_request(text, approved=approve)
        result["inputs"]["request_sha256"] = sha256(request_path)
        (evidence / "request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if request["status"] != "PASS":
            _fail("REVIEW_REQUIRED" if request["status"] == "REVIEW_REQUIRED" else "FAIL", "REQUEST_NOT_ADMITTED",
                  "The request is missing, conflicting or outside the approved experiment", "Resolve the preserved request questions")
        _record_step(result, "admission", "PASS", request="evidence/request.json")
        candidate = deterministic_candidate(request)
        if provider is not None:
            candidate, model_record, _ = invoke_provider(provider, request, timeout_s=300, authorized=model_authorized)
            result["model"] = model_record
        result["mode"] = candidate["mode"]
        candidate_path.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _record_step(result, "candidate", "PASS", mode=candidate["mode"], sha256=candidate_sha256(candidate))
        library = Path(library)
        if library.is_symlink() or not library.is_dir():
            _fail("BLOCKED", "LIBRARY_REJECTED", "library must be a trusted non-link directory", "Select the installed KiCad share directory")
        library = library.resolve(strict=True)
        cli = _regular_file(cli, "KiCad CLI")
        renderer = _regular_file(renderer, "PDF preview renderer") if export and renderer is not None else None
        if project_dir is not None:
            _copy_project(project_dir, project)
            generation_mode = "isolated_candidate_project"
        else:
            native.generate(library, candidate, project)
            generation_mode = "candidate_driven_native_generation"
        _record_step(result, "generate", "PASS", topology="five_components_four_nets_two_independent_branches",
                     mode=generation_mode)
        before = _snapshot(project, library, cli, candidate_path, renderer)
        result["inputs"]["native_sha256"] = before
        os.environ.update(KICAD_CONFIG_HOME=str(output / "config"), KICAD_DOCUMENTS_HOME=str(output / "config"),
                          KICAD10_FOOTPRINT_DIR=str(library / "footprints"), KICAD10_SYMBOL_DIR=str(library / "symbols"),
                          KICAD10_3DMODEL_DIR=str(library / "3dmodels"))
        adapter = adapter_factory(project, cli, timeout=timeout)
        try:
            version = adapter.probe()
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            _fail("TOOL_ERROR", "TOOL_PROBE_FAILED", str(exc), "Restore the admitted KiCad CLI path")
        if version.strip() != "10.0.8":
            _fail("BLOCKED", "TOOL_VERSION_MISMATCH", "Expected KiCad 10.0.8, found " + version, "Select the admitted KiCad")
        _record_step(result, "probe", "PASS", tool_version=version)
        for name, method, accepted in (("erc", lambda: adapter.run_erc(native.NAME + ".kicad_sch"), "passed"),
                                      ("drc", lambda: adapter.run_drc(native.NAME + ".kicad_pcb", schematic_parity=True), "passed")):
            report = method()
            _assert_same(before, project, library, cli, candidate_path, renderer)
            _require_check(result, name, report, evidence, accepted)
        report = adapter.export_netlist(native.NAME + ".kicad_sch")
        _assert_same(before, project, library, cli, candidate_path, renderer)
        _require_check(result, "netlist", report, evidence, "exported")
        nets = validate_xml(evidence / "netlist.xml", candidate)
        (evidence / "xml-readback.json").write_text(json.dumps(nets, indent=2) + "\n", encoding="utf-8")
        _record_step(result, "xml", "PASS", components=5, networks=len(nets))
        readback = read_project(project, candidate, library)
        (evidence / "readback.json").write_text(json.dumps(readback, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _record_step(result, "readback", "PASS", outline_mm=readback["outline_mm"], copper_layers=2)
        _assert_same(before, project, library, cli, candidate_path, renderer)
        if export:
            bindings = _exports(project, output / "exports", library, candidate, cli, renderer, evidence, timeout)
            _record_step(result, "export", "PASS", outputs=len(bindings))
            _assert_same(before, project, library, cli, candidate_path, renderer)
            _record_step(result, "post_export_dependencies", "PASS")
        else:
            _record_step(result, "export", "NOT_REQUESTED")
        result["dependencies"] = {"scope": "Candidate, five native files, referenced symbol/footprint/model/template inputs, CLI and actual renderer",
                                  "before": before, "after": _snapshot(project, library, cli, candidate_path, renderer),
                                  "configuration_after": {path.relative_to(output).as_posix(): sha256(path)
                                                          for path in output.glob("config/**/*") if path.is_file()}}
        if export and renderer is None:
            _fail("BLOCKED", "DERIVED_PREVIEWS_BLOCKED", "15 KiCad outputs passed readback; two derived PNG previews require an admitted PDF renderer",
                  "Keep Windows G-EXPORT BLOCKED; do not infer recovery from the central supplement")
        result["status"] = "PASS"
        result["stage_status"] = "DETERMINISTIC_DUAL_LED_DIGITAL_PASS_NOT_MODEL_OR_PRODUCTION"
    except WorkflowFailure as exc:
        result["status"], code = exc.status, EXIT_CODES[exc.status]
        result["diagnostics"].append({"code": exc.code, "message": exc.message, "next_action": exc.next_action})
    except ModelAdmissionBlocked as exc:
        result["status"], code = "BLOCKED", 2
        result["diagnostics"].append({"code": "MODEL_ADMISSION_BLOCKED", "message": str(exc), "next_action": "Keep deterministic mode"})
    except (OSError, subprocess.TimeoutExpired, TimeoutError) as exc:
        result["status"], code = "TOOL_ERROR", 3
        result["diagnostics"].append({"code": "TOOL_OR_PROVIDER_EXECUTION_FAILURE", "message": str(exc), "next_action": "Inspect preserved evidence"})
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        result["status"], code = "FAIL", 1
        result["diagnostics"].append({"code": "INPUT_OR_VALIDATION_FAILURE", "message": str(exc), "next_action": "Correct the rejected structured input"})
    except Exception as exc:
        result["status"], code = "TOOL_ERROR", 3
        result["diagnostics"].append({"code": "UNEXPECTED_WORKFLOW_FAILURE", "error_type": type(exc).__name__,
                                      "message": str(exc), "next_action": "Inspect the preserved failure; no export or success is permitted"})
    finally:
        for name, value in old_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        for folder in project.glob(".pcb-agent-run-*") if project.exists() else ():
            import shutil
            shutil.rmtree(folder)
        result["finished_at"] = _now()
        result["exit_code"] = code
        result["output_sha256"] = {path.relative_to(output).as_posix(): sha256(path) for path in sorted(output.rglob("*"))
                                   if path.is_file() and path.name != "result.json"}
        (output / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return code, result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True, help="UTF-8 request for the exact authorized dual-LED experiment")
    parser.add_argument("--approve-r07-experiment", action="store_true", help="explicitly approve this bounded experiment, not a model")
    parser.add_argument("--library", type=Path, required=True, help="trusted installed KiCad share/kicad directory")
    parser.add_argument("--cli", type=Path, required=True, help="trusted KiCad 10.0.8 CLI")
    parser.add_argument("--output-dir", type=Path, required=True, help="new output directory; never overwritten")
    parser.add_argument("--export", action="store_true", help="export 15 KiCad outputs; derived PNGs remain blocked without a trusted renderer")
    parser.add_argument("--pdftoppm", type=Path, help="optional existing trusted PDF renderer")
    parser.add_argument("--project-dir", type=Path, help="isolated candidate-bound native project to copy, never modify")
    parser.add_argument("--timeout", type=float, default=120, help="per-KiCad-operation timeout, at most 120 seconds")
    args = parser.parse_args(argv)
    try:
        code, result = run_workflow(args.request, args.library, args.cli, args.output_dir,
                                    approve=args.approve_r07_experiment, export=args.export,
                                    renderer=args.pdftoppm, project_dir=args.project_dir, timeout=args.timeout)
    except (OSError, ValueError) as exc:
        code, result = 1, {"status": "FAIL", "diagnostics": [{"code": "OUTPUT_OR_INPUT_REJECTED", "message": str(exc)}]}
    print(json.dumps({"status": result["status"], "exit_code": code, "result": str(args.output_dir / "result.json"),
                      "production_ready": False}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
