"""Synthetic dispatch tests only; real KiCad evidence is produced separately."""
import copy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pcb_agent import led_workflow as workflow
from pcb_agent.eda.kicad_cli import RunReport


class FakeAdapter:
    behaviors = {}
    calls = []
    on_erc = None

    def __init__(self, project, cli, timeout=120):
        self.project = Path(project)
        self.cli = cli
        self.timeout = timeout

    def probe(self):
        type(self).calls.append("probe")
        return "10.0.8"

    def report(self, operation):
        status = type(self).behaviors.get(operation, "exported" if operation == "netlist" else "passed")
        folder = self.project / (".pcb-agent-run-" + operation)
        folder.mkdir()
        artifact = folder / (operation + (".xml" if operation == "netlist" else ".json"))
        artifact.write_text("<export/>" if operation == "netlist" else "{}", encoding="utf-8")
        return RunReport(operation, status=status, artifact=str(artifact),
                         diagnostic="synthetic " + status)

    def run_erc(self, source):
        type(self).calls.append("erc")
        if type(self).on_erc:
            type(self).on_erc(self.project)
        return self.report("erc")

    def run_drc(self, source, *, schematic_parity=False):
        type(self).calls.append(("drc", schematic_parity))
        return self.report("drc")

    def export_netlist(self, source):
        type(self).calls.append("netlist")
        return self.report("netlist")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.library = self.root / "library"
        self.library.mkdir()
        for part in workflow.led_template.PARTS.values():
            symbol_family, _ = part[1].split(":")
            footprint_family, footprint_name = part[2].split(":")
            for path in (self.library / "symbols" / (symbol_family + ".kicad_sym"),
                         self.library / "footprints" / (footprint_family + ".pretty") / (footprint_name + ".kicad_mod"),
                         self.library / "3dmodels" / (footprint_family + ".3dshapes") / (footprint_name + ".step")):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(path.name, encoding="utf-8")
        for name in ("sym-lib-table", "fp-lib-table"):
            path = self.library / "template" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(name, encoding="utf-8")
        self.cli = self.root / "kicad-cli.exe"
        self.cli.write_bytes(b"cli")
        self.renderer = self.root / "pdftoppm.exe"
        self.renderer.write_bytes(b"renderer")
        self.spec = self.root / "spec.json"
        self.spec.write_text(json.dumps(workflow.fixed_spec()), encoding="utf-8")
        self.output_number = 0
        FakeAdapter.behaviors = {}
        FakeAdapter.calls = []
        FakeAdapter.on_erc = None

    def generate(self, library, destination):
        destination.mkdir()
        for name in workflow.PROJECT_FILES:
            (destination / name).write_text(name, encoding="utf-8")

    def invoke(self, **kwargs):
        self.output_number += 1
        output = self.root / ("output-" + str(self.output_number))
        with patch.object(workflow.led_template, "generate", side_effect=self.generate), \
                patch.object(workflow, "read_project", return_value={"outline_mm": [29, 16]}), \
                patch.object(workflow, "validate_xml", return_value={"/+5V": [], "/LED_A": [], "/GND": []}):
            code, result = workflow.run_workflow(self.spec, self.library, self.cli, output,
                                                 adapter_factory=FakeAdapter, **kwargs)
        return code, result, output

    def test_fixed_spec_drives_admission(self):
        for path, value in (("unknown", True), ("supply.max_v", 5.5), ("ambient.max_c", 60),
                            ("parts.D1.mpn", "OTHER"), ("parts.D1.pins.1", "LED_A"),
                            ("board.copper_layers", 4)):
            with self.subTest(path=path):
                data = copy.deepcopy(workflow.fixed_spec())
                target = data
                fields = path.split(".")
                for field in fields[:-1]:
                    target = target[field]
                target[fields[-1]] = value
                self.spec.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    workflow.load_spec(self.spec)

    def test_duplicate_json_field_rejected(self):
        self.spec.write_text('{"schema":"r06-fixed-led/v1","schema":"duplicate"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            workflow.load_spec(self.spec)

    def test_successful_dispatch_and_machine_result(self):
        code, result, output = self.invoke()
        self.assertEqual((code, result["status"]), (0, "PASS"))
        self.assertEqual(result["stage_status"], "DIGITAL_FIXTURE_PASS_NOT_FULL_STAGE_PASS")
        self.assertEqual(result["knowledge"]["status"], "UNKNOWN")
        self.assertFalse(result["production_ready"])
        self.assertEqual(FakeAdapter.calls, ["probe", "erc", ("drc", True), "netlist"])
        self.assertTrue((output / "evidence" / "drc-adapter.json").is_file())
        self.assertEqual(result["steps"]["export"]["status"], "NOT_REQUESTED")
        self.assertFalse((output / "exports").exists())
        saved = json.loads((output / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], "PASS")
        self.assertNotIn("result.json", saved["output_sha256"])

    def test_failed_check_stops_later_steps_and_export(self):
        FakeAdapter.behaviors = {"erc": "failed"}
        with patch.object(workflow, "_exports") as exports:
            code, result, output = self.invoke(export=True, renderer=self.renderer)
        self.assertEqual((code, result["status"]), (1, "FAIL"))
        self.assertEqual(FakeAdapter.calls, ["probe", "erc"])
        exports.assert_not_called()
        self.assertFalse((output / "exports").exists())
        self.assertEqual(result["diagnostics"][0]["code"], "EDA_FAILED")
        self.assertTrue(result["diagnostics"][0]["next_action"])

    def test_review_required_is_distinct(self):
        FakeAdapter.behaviors = {"drc": "review_required"}
        code, result, _ = self.invoke()
        self.assertEqual((code, result["status"]), (4, "REVIEW_REQUIRED"))
        self.assertEqual(result["diagnostics"][0]["code"], "EDA_REVIEW_REQUIRED")

    def test_tool_error_is_distinct(self):
        FakeAdapter.behaviors = {"netlist": "tool_error"}
        code, result, _ = self.invoke()
        self.assertEqual((code, result["status"]), (3, "TOOL_ERROR"))
        self.assertNotIn("readback", result["steps"])

    def test_missing_tool_is_blocked(self):
        output = self.root / "missing-tool-output"
        with patch.object(workflow.led_template, "generate", side_effect=self.generate):
            code, result = workflow.run_workflow(self.spec, self.library, self.root / "missing.exe", output,
                                                 adapter_factory=FakeAdapter)
        self.assertEqual((code, result["status"]), (2, "BLOCKED"))
        self.assertEqual(result["diagnostics"][0]["code"], "MISSING_OR_UNSAFE_INPUT")

    def test_native_dependency_change_blocks_success(self):
        FakeAdapter.on_erc = staticmethod(lambda project: (project / "sym-lib-table").write_text("changed", encoding="utf-8"))
        code, result, _ = self.invoke()
        self.assertEqual((code, result["status"]), (3, "TOOL_ERROR"))
        self.assertEqual(result["diagnostics"][0]["code"], "NATIVE_DEPENDENCY_CHANGED")

    def test_existing_project_is_copied_and_failure_isolated(self):
        source = self.root / "source-project"
        source.mkdir()
        for name in workflow.PROJECT_FILES:
            (source / name).write_text("original " + name, encoding="utf-8")
        FakeAdapter.behaviors = {"drc": "failed"}
        code, result, output = self.invoke(project_dir=source)
        self.assertEqual((code, result["status"]), (1, "FAIL"))
        self.assertEqual(result["steps"]["generate"]["mode"], "isolated_existing_project_copy")
        self.assertEqual(FakeAdapter.calls, ["probe", "erc", ("drc", True)])
        for name in workflow.PROJECT_FILES:
            self.assertEqual((source / name).read_text(encoding="utf-8"), "original " + name)
        self.assertFalse((output / "exports").exists())

    def test_export_dispatch_only_after_checks(self):
        def exported(project, destination, cli, renderer, evidence, timeout):
            destination.mkdir()
            (destination / "synthetic").write_text("dispatch only", encoding="utf-8")
            return {str(index): {} for index in range(17)}
        with patch.object(workflow, "_exports", side_effect=exported) as call:
            code, result, output = self.invoke(export=True, renderer=self.renderer)
        self.assertEqual((code, result["steps"]["export"]["outputs"]), (0, 17))
        call.assert_called_once()
        self.assertTrue((output / "exports" / "synthetic").is_file())

    def test_missing_preview_renderer_is_blocked_after_15_outputs(self):
        def exported(project, destination, cli, renderer, evidence, timeout):
            destination.mkdir()
            return {str(index): {} for index in range(15)}
        with patch.dict(os.environ, {"KICAD_CONFIG_HOME": "before"}), \
                patch.object(workflow, "_exports", side_effect=exported):
            code, result, _ = self.invoke(export=True)
            self.assertEqual(os.environ["KICAD_CONFIG_HOME"], "before")
        self.assertEqual((code, result["status"]), (2, "BLOCKED"))
        self.assertEqual(result["steps"]["export"]["outputs"], 15)
        self.assertEqual(result["diagnostics"][0]["code"], "DERIVED_PREVIEWS_BLOCKED")

    def test_failed_export_keeps_isolated_artifacts(self):
        def failed(*args):
            destination = args[1]
            destination.mkdir()
            (destination / "failed-artifact").write_text("keep", encoding="utf-8")
            raise workflow.WorkflowFailure("TOOL_ERROR", "EXPORT_COMMAND_FAILED", "synthetic", "inspect")
        with patch.object(workflow, "_exports", side_effect=failed):
            code, result, output = self.invoke(export=True, renderer=self.renderer)
        self.assertEqual((code, result["status"]), (3, "TOOL_ERROR"))
        self.assertTrue((output / "exports" / "failed-artifact").is_file())
        self.assertNotEqual(result["status"], "PASS")

    def test_output_is_never_overwritten(self):
        output = self.root / "existing"
        output.mkdir()
        with self.assertRaises(ValueError):
            workflow.run_workflow(self.spec, self.library, self.cli, output, adapter_factory=FakeAdapter)

    def test_timeout_outside_contract_rejected(self):
        code, result, _ = self.invoke(timeout=121)
        self.assertEqual((code, result["diagnostics"][0]["code"]), (1, "TIMEOUT_REJECTED"))

    def test_post_export_snapshot_covers_renderer(self):
        def exported(project, destination, cli, renderer, evidence, timeout):
            destination.mkdir()
            return {str(index): {} for index in range(17)}
        with patch.object(workflow, "_exports", side_effect=exported):
            code, result, _ = self.invoke(export=True, renderer=self.renderer)
        self.assertEqual(code, 0)
        self.assertEqual(result["steps"]["post_export_dependencies"]["status"], "PASS")
        self.assertIn("renderer", result["dependencies"]["before"])
        self.assertEqual(result["dependencies"]["before"], result["dependencies"]["after"])

    def test_post_export_mutation_blocks_success(self):
        for target in ("project", "renderer"):
            with self.subTest(target=target):
                def exported(project, destination, cli, renderer, evidence, timeout):
                    destination.mkdir()
                    if target == "project":
                        (project / "indicator.kicad_pcb").write_text("changed", encoding="utf-8")
                    else:
                        self.renderer.write_bytes(b"changed renderer")
                    return {str(index): {} for index in range(17)}
                with patch.object(workflow, "_exports", side_effect=exported):
                    code, result, _ = self.invoke(export=True, renderer=self.renderer)
                self.assertEqual((code, result["status"]), (3, "TOOL_ERROR"))
                self.assertEqual(result["diagnostics"][0]["code"], "NATIVE_DEPENDENCY_CHANGED")
                self.assertNotEqual(result["status"], "PASS")

    def test_help(self):
        with patch("sys.stdout", new_callable=io.StringIO) as stdout:
            with self.assertRaises(SystemExit) as raised:
                workflow.main(["--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("fixed R06 LED fixture", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
