"""Synthetic dispatch tests for the R07 entry; real KiCad results are not simulated here."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pcb_agent.design import native, workflow
from pcb_agent.design.candidate import deterministic_candidate
from pcb_agent.design.requirements import parse_request
from pcb_agent.eda.kicad_cli import RunReport
from tests.test_design_native import make_library, xml_for_candidate
from tests.test_design_requirements import MockProvider, ZH


class FakeAdapter:
    candidate = None
    behavior = {}
    calls = []
    on_erc = None

    def __init__(self, project, cli, timeout=120):
        self.project = Path(project)

    def probe(self):
        type(self).calls.append("probe")
        return "10.0.8"

    def report(self, operation):
        type(self).calls.append(operation if operation != "drc" else ("drc", True))
        if type(self).behavior.get(operation) == "timeout":
            raise subprocess.TimeoutExpired("synthetic-kicad", 120)
        folder = self.project / (".pcb-agent-run-" + operation)
        folder.mkdir()
        artifact = folder / (operation + (".xml" if operation == "netlist" else ".json"))
        if operation == "netlist":
            artifact.write_bytes(xml_for_candidate(type(self).candidate))
        else:
            artifact.write_text("{}", encoding="utf-8")
        status = type(self).behavior.get(operation, "exported" if operation == "netlist" else "passed")
        return RunReport(operation, status=status, artifact=str(artifact), diagnostic="synthetic")

    def run_erc(self, source):
        if type(self).on_erc:
            type(self).on_erc(self.project)
        return self.report("erc")

    def run_drc(self, source, *, schematic_parity=False):
        assert schematic_parity
        return self.report("drc")

    def export_netlist(self, source):
        return self.report("netlist")


class DesignWorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.library = make_library(self.root)
        self.cli = self.root / "kicad-cli.exe"
        self.cli.write_bytes(b"synthetic executable")
        self.renderer = self.root / "pdftoppm.exe"
        self.renderer.write_bytes(b"synthetic renderer")
        self.request = self.root / "request.txt"
        self.request.write_text(ZH, encoding="utf-8")
        self.count = 0
        FakeAdapter.candidate = deterministic_candidate(parse_request(ZH, approved=True))
        FakeAdapter.behavior = {}
        FakeAdapter.calls = []
        FakeAdapter.on_erc = None

    def invoke(self, **kwargs):
        self.count += 1
        output = self.root / ("output-" + str(self.count))
        code, result = workflow.run_workflow(self.request, self.library, self.cli, output,
                                             adapter_factory=FakeAdapter, **kwargs)
        return code, result, output

    def test_approved_deterministic_run_has_five_part_native_readback(self):
        code, result, output = self.invoke(approve=True)
        self.assertEqual((code, result["status"]), (0, "PASS"))
        self.assertEqual(result["mode"], "DETERMINISTIC")
        self.assertEqual(result["model"]["status"], "BLOCKED")
        self.assertEqual(result["model"]["calls"], 0)
        self.assertEqual(FakeAdapter.calls, ["probe", "erc", ("drc", True), "netlist"])
        self.assertEqual(result["steps"]["xml"]["components"], 5)
        self.assertEqual(result["steps"]["xml"]["networks"], 4)
        self.assertEqual(result["steps"]["readback"]["copper_layers"], 2)
        self.assertFalse((output / "exports").exists())
        self.assertFalse(result["production_ready"])

    def test_unapproved_and_conflicting_requests_do_not_generate(self):
        code, result, output = self.invoke()
        self.assertEqual((code, result["status"]), (4, "REVIEW_REQUIRED"))
        self.assertFalse((output / "project" / native.NAME).exists())
        self.request.write_text(ZH + " 再使用12V供电。", encoding="utf-8")
        code, result, output = self.invoke(approve=True)
        self.assertEqual((code, result["status"]), (1, "FAIL"))
        self.assertEqual(FakeAdapter.calls, [])
        self.assertFalse((output / "project" / native.NAME).exists())

    def test_failed_tool_review_and_timeout_never_export(self):
        cases = (("erc", "failed", 1), ("drc", "review_required", 4), ("netlist", "tool_error", 3),
                 ("drc", "timeout", 3))
        for operation, behavior, expected in cases:
            with self.subTest(operation=operation, behavior=behavior):
                FakeAdapter.behavior = {operation: behavior}
                with patch.object(workflow, "_exports") as exports:
                    code, result, output = self.invoke(approve=True, export=True)
                self.assertEqual(code, expected)
                self.assertNotEqual(result["status"], "PASS")
                self.assertFalse((output / "exports").exists())
                exports.assert_not_called()
        FakeAdapter.behavior = {}

    def test_invalid_or_unauthorized_provider_never_generates(self):
        candidate = deterministic_candidate(parse_request(ZH, approved=True))
        candidate["mode"] = "MOCK"
        provider = MockProvider(candidate)
        code, result, output = self.invoke(approve=True, provider=provider, model_authorized=False)
        self.assertEqual((code, result["status"]), (2, "BLOCKED"))
        self.assertEqual(provider.calls, 0)
        self.assertFalse((output / "project" / native.NAME).exists())

    def test_missing_renderer_remains_blocked_after_export(self):
        def exported(project, destination, library, candidate, cli, renderer, evidence, timeout):
            destination.mkdir()
            return {str(index): {} for index in range(15)}
        with patch.object(workflow, "_exports", side_effect=exported):
            code, result, _ = self.invoke(approve=True, export=True)
        self.assertEqual((code, result["status"]), (2, "BLOCKED"))
        self.assertEqual(result["steps"]["export"]["outputs"], 15)
        self.assertEqual(result["diagnostics"][0]["code"], "DERIVED_PREVIEWS_BLOCKED")

    def test_post_export_native_or_renderer_change_blocks(self):
        for target in ("renderer", "native"):
            with self.subTest(target=target):
                def exported(project, destination, library, candidate, cli, renderer, evidence, timeout):
                    destination.mkdir()
                    if target == "renderer":
                        renderer.write_bytes(b"changed after export")
                    else:
                        (project / (native.NAME + ".kicad_pcb")).write_text("changed", encoding="utf-8")
                    return {str(index): {} for index in range(17)}
                with patch.object(workflow, "_exports", side_effect=exported):
                    code, result, _ = self.invoke(approve=True, export=True, renderer=self.renderer)
                self.assertEqual((code, result["status"]), (3, "TOOL_ERROR"))
                self.assertEqual(result["diagnostics"][0]["code"], "NATIVE_DEPENDENCY_CHANGED")
                self.assertNotIn("post_export_dependencies", result["steps"])

    def test_isolated_negative_source_is_unchanged_and_not_exported(self):
        source = self.root / "negative-source"
        native.generate(self.library, FakeAdapter.candidate, source)
        path = source / (native.NAME + ".kicad_pcb")
        original = path.read_bytes()
        path.write_bytes(original.replace(b'(net "/GND")', b'(net "/+5V")', 1))
        before = path.read_bytes()
        FakeAdapter.behavior = {"drc": "failed"}
        code, result, output = self.invoke(approve=True, export=True, project_dir=source)
        self.assertEqual((code, result["status"]), (1, "FAIL"))
        self.assertEqual(result["steps"]["generate"]["mode"], "isolated_candidate_project")
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((output / "exports").exists())

    def test_timeout_outside_existing_bound_rejected(self):
        code, result, _ = self.invoke(approve=True, timeout=121)
        self.assertEqual((code, result["status"]), (1, "FAIL"))
        self.assertEqual(result["diagnostics"][0]["code"], "TIMEOUT_REJECTED")


if __name__ == "__main__":
    unittest.main()
