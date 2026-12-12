import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from pcb_agent.eda.kicad_cli import KiCadCLIAdapter
from pcb_agent.agents.orchestrator import MasterAgent
from pcb_agent.models import Circuit


class KiCadAdapterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = self.root / "kicad-cli.exe"
        self.exe.touch()
        self.sch = self.root / "board.kicad_sch"
        self.pcb = self.root / "board.kicad_pcb"
        self.sch.write_text("fixture")
        self.pcb.write_text("fixture")
        self.calls = []

    def adapter(self, data=None, code=0, mutate=False, timeout=False):
        def runner(args, **kwargs):
            self.calls.append((args, kwargs))
            if args[-1] == "--version":
                return subprocess.CompletedProcess(args, 0, "10.0.8\n", "")
            if timeout:
                raise subprocess.TimeoutExpired(args, 1)
            if data is not None:
                Path(args[args.index("--output")+1]).write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
            if mutate:
                self.sch.write_text("changed")
            return subprocess.CompletedProcess(args, code, "", "")
        return KiCadCLIAdapter(self.root, self.exe, runner=runner)

    def erc(self, findings=None, **extra):
        return {"kicad_version": "10.0.8", "sheets": [{"violations": findings or []}], "ignored_checks": [], "included_severities": ["error", "warning", "exclusion"], **extra}

    def test_clean_erc(self):
        r = self.adapter(self.erc()).run_erc(self.sch.name)
        self.assertEqual((r.status, r.errors, r.warnings), ("passed", 0, 0))
        self.assertEqual(r.input_sha256, r.input_sha256_after)
        self.assertTrue(r.artifact_sha256)
        self.assertEqual(r.severity_coverage, "complete")
        self.assertFalse(r.production_ready)
        self.assertFalse(self.calls[-1][1]["shell"])

    def test_erc_nested_error(self):
        r = self.adapter(self.erc([{"severity": "error"}]), 5).run_erc(self.sch.name)
        self.assertEqual((r.status, r.errors), ("failed", 1))

    def test_drc_unconnected(self):
        data = {"kicad_version":"10.0.8","violations":[],"unconnected_items":[{"severity":"error"}],"schematic_parity":[],"ignored_checks":[]}
        self.assertEqual(self.adapter(data, 5).run_drc(self.pcb.name).errors, 1)

    def test_exclusion(self):
        self.assertEqual(self.adapter(self.erc([{"severity":"exclusion"}])).run_erc(self.sch.name).status, "review_required")

    def test_ignored_checks(self):
        self.assertEqual(self.adapter(self.erc(ignored_checks=[{"key":"x"}])).run_erc(self.sch.name).status, "review_required")

    def test_missing_ignored_metadata(self):
        data = self.erc()
        del data["ignored_checks"]
        self.assertEqual(self.adapter(data).run_erc(self.sch.name).status, "review_required")

    def test_missing_severity_coverage(self):
        data = self.erc()
        del data["included_severities"]
        r = self.adapter(data).run_erc(self.sch.name)
        self.assertEqual((r.status, r.severity_coverage), ("review_required", "unknown"))

    def test_partial_severity_coverage(self):
        for included in ([], ["error"], ["error", "warning"]):
            with self.subTest(included=included):
                r = self.adapter(self.erc(included_severities=included)).run_erc(self.sch.name)
                self.assertEqual((r.status, r.severity_coverage), ("review_required", "partial"))

    def test_invalid_severity_coverage(self):
        for included in ("error", ["error", "error"], ["unknown"], [{}]):
            with self.subTest(included=included):
                r = self.adapter(self.erc(included_severities=included)).run_erc(self.sch.name)
                self.assertEqual(r.status, "tool_error")

    def test_partial_coverage_does_not_mask_errors(self):
        r = self.adapter(self.erc([{"severity": "error"}], included_severities=["error"]), 5).run_erc(self.sch.name)
        self.assertEqual((r.status, r.severity_coverage, r.errors), ("failed", "partial", 1))

    def test_drc_requires_full_severity_coverage(self):
        data = {"kicad_version": "10.0.8", "violations": [], "unconnected_items": [],
                "schematic_parity": [], "ignored_checks": [], "included_severities": ["error"]}
        r = self.adapter(data).run_drc(self.pcb.name)
        self.assertEqual((r.status, r.severity_coverage), ("review_required", "partial"))
        data["included_severities"] = ["error", "warning", "exclusion"]
        r = self.adapter(data).run_drc(self.pcb.name)
        self.assertEqual((r.status, r.severity_coverage), ("passed", "complete"))

    def test_malformed(self):
        for data in ({}, b"invalid", self.erc([{"severity":"unknown"}])):
            with self.subTest(data=data):
                self.assertEqual(self.adapter(data).run_erc(self.sch.name).status, "tool_error")

    def test_tool_exit(self):
        self.assertEqual(self.adapter(self.erc(), 3).run_erc(self.sch.name).status, "tool_error")

    def test_inconsistent_exit(self):
        self.assertEqual(self.adapter(self.erc(), 5).run_erc(self.sch.name).status, "tool_error")

    def test_missing_output(self):
        self.assertEqual(self.adapter().run_erc(self.sch.name).status, "tool_error")

    def test_timeout(self):
        self.assertEqual(self.adapter(timeout=True).run_erc(self.sch.name).status, "tool_error")

    def test_changed_source(self):
        self.assertEqual(self.adapter(self.erc(), mutate=True).run_erc(self.sch.name).status, "tool_error")

    def test_outside_workspace(self):
        with tempfile.TemporaryDirectory() as other:
            path = Path(other)/"outside.kicad_sch"
            path.touch()
            self.assertEqual(self.adapter(self.erc()).run_erc(path).status, "tool_error")
            self.assertEqual(self.calls, [])

    def test_wrong_suffix(self):
        self.assertEqual(self.adapter(self.erc()).run_erc(self.pcb.name).status, "tool_error")

    def test_netlist(self):
        xml = b"<export><components><comp ref='R1'/></components><nets><net name='GND'/></nets></export>"
        r = self.adapter(xml).export_netlist(self.sch.name)
        self.assertEqual((r.status, r.netlist_counts), ("exported", {"components":1,"nets":1}))
        self.assertIn("kicadxml", r.command)

    def test_invalid_xml(self):
        self.assertEqual(self.adapter(b"<export/>").export_netlist(self.sch.name).status, "tool_error")

    def test_injected_adapter(self):
        result = MasterAgent(self.adapter()).validate(Circuit("test", (), ()))
        self.assertTrue(result["eda"]["configured"])
        self.assertEqual(result["eda"]["erc"], "not_run")
        self.assertFalse(result["production_ready"])
