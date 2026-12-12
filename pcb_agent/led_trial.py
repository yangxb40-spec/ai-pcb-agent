"""One bounded LED design trial using a trusted local Gordian binary and KiCad."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from pcb_agent.eda.kicad_cli import KiCadCLIAdapter, digest

PROMPT = (
    "Create a new 5 V DC red LED indicator PCB, two layers, low voltage only. "
    "Exactly three physical components: J1 2-pin connector (pin 1 +5V, pin 2 GND), "
    "R1 330 ohm 1/4 W resistor (pin 1 +5V, pin 2 LED_A), D1 red LED "
    "(pin 2 anode LED_A, pin 1 cathode GND). Use stock KiCad symbols and footprints, "
    "appropriate power flags if needed, no ignored or excluded rule changes. "
    "Create a saved, routed native KiCad schematic and PCB with matching basenames. "
    "Run real ERC and DRC; do not claim production approval."
)
EXPECTED_NETS = {frozenset(n) for n in (
    (("J1", "1"), ("R1", "1")), (("R1", "2"), ("D1", "2")),
    (("D1", "1"), ("J1", "2")),
)}


def check_topology(path):
    root = ET.parse(path).getroot()  # only the adapter-validated local XML export
    parts = root.findall("./components/comp")
    refs = [p.get("ref") for p in parts]
    resistor = next((p for p in parts if p.get("ref") == "R1"), None)
    value = (resistor.findtext("value", "") if resistor is not None else "").lower().replace(" ", "")
    nets = [frozenset((node.get("ref"), node.get("pin")) for node in net.findall("node"))
            for net in root.findall("./nets/net")]
    return (sorted(refs, key=str) == ["D1", "J1", "R1"] and
            value in {"330", "330r", "330ohm", "330Ω".lower()} and
            len(nets) == 3 and set(nets) == EXPECTED_NETS)


def run_trial(engine, out, *, kicad=None, allow_model_call=False):
    if not allow_model_call:
        raise ValueError("Explicit --allow-model-call required; configured provider may charge or transmit the prompt")
    engine = Path(engine).resolve(strict=True)
    if not engine.is_file():
        raise ValueError("Expected a trusted local Gordian executable")
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    project = out / "project"
    project.mkdir()
    report = {"status": "blocked", "production_ready": False,
              "engine_sha256": digest(engine), "prompt": PROMPT, "steps": {}}
    steps = report["steps"]
    try:
        adapter = KiCadCLIAdapter(project, executable=kicad)
        report["kicad_version"] = adapter.probe()
        cmd = [str(engine), "agent", "--project", str(project), "--budget", "180",
               "--max-builds", "6", PROMPT]
        report["engine_command"] = cmd
        with (out / "engine.log").open("wb") as log:
            process = subprocess.run(cmd, cwd=project, stdout=log, stderr=subprocess.STDOUT,
                                     shell=False, timeout=300)
        steps["engine"] = process.returncode
        if process.returncode != 0:
            return report
        if any(p.is_symlink() for p in project.rglob("*")):
            raise ValueError("Generated project contains symbolic links")
        sheets = list(project.glob("*.kicad_sch"))
        boards = list(project.glob("*.kicad_pcb"))
        if len(sheets) != 1 or len(boards) != 1 or sheets[0].stem != boards[0].stem:
            raise ValueError("Expected one matching root schematic and PCB for this single-sheet trial")
        sch, pcb = sheets[0], boards[0]
        for name, result in (("erc", adapter.run_erc(sch)),
                             ("drc", adapter.run_drc(pcb, schematic_parity=True)),
                             ("netlist", adapter.export_netlist(sch))):
            steps[name] = result.status
            (out / (name + ".json")).write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")
            if name == "netlist" and result.status == "exported":
                steps["topology"] = "passed" if check_topology(result.artifact) else "failed"
        if (steps.get("erc"), steps.get("drc"), steps.get("netlist"), steps.get("topology")) == (
                "passed", "passed", "exported", "passed"):
            report["status"] = "experimental_checks_passed"
    except (OSError, ValueError, subprocess.TimeoutExpired, ET.ParseError) as exc:
        report["diagnostic"] = str(exc)
    finally:
        (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        manifest = {p.relative_to(out).as_posix(): digest(p) for p in sorted(out.rglob("*"))
                    if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(out)}
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--kicad", type=Path)
    parser.add_argument("--allow-model-call", action="store_true")
    args = parser.parse_args()
    try:
        result = run_trial(args.engine, args.out, kicad=args.kicad,
                           allow_model_call=args.allow_model_call)
    except (ValueError, OSError) as exc:
        parser.exit(2, str(exc) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "experimental_checks_passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
