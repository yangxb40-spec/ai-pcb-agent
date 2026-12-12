import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pcb_agent.eda.kicad_cli import KiCadCLIAdapter, RunReport
from pcb_agent.led_trial import check_topology, run_trial

XML = b"""<export><components><comp ref="J1"/><comp ref="R1"><value>330</value></comp><comp ref="D1"/></components><nets><net><node ref="J1" pin="1"/><node ref="R1" pin="1"/></net><net><node ref="R1" pin="2"/><node ref="D1" pin="2"/></net><net><node ref="D1" pin="1"/><node ref="J1" pin="2"/></net></nets></export>"""


class LedTrialTests(unittest.TestCase):
    def test_topology(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "netlist.xml"
            path.write_bytes(XML)
            self.assertTrue(check_topology(path))
            path.write_bytes(XML.replace(b'<value>330</value>', b'<value>0</value>'))
            self.assertFalse(check_topology(path))
            path.write_bytes(XML.replace(b'ref="D1" pin="2"', b'ref="D1" pin="1"'))
            self.assertFalse(check_topology(path))

    def test_model_call_requires_opt_in(self):
        with self.assertRaisesRegex(ValueError, "Explicit"):
            run_trial("unused", "unused")

    def test_trial_mock_clean_and_failed(self):
        for drc_status in ("passed", "failed"):
            with self.subTest(drc=drc_status), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                engine = root / "gordian.exe"
                engine.touch()
                out = root / "evidence"
                def generate(cmd, **kwargs):
                    project = Path(cmd[cmd.index("--project") + 1])
                    (project / "design.kicad_sch").touch()
                    (project / "design.kicad_pcb").touch()
                    (project / "net.xml").write_bytes(XML)
                    return subprocess.CompletedProcess(cmd, 0)
                with patch("pcb_agent.led_trial.subprocess.run", side_effect=generate), patch("pcb_agent.led_trial.KiCadCLIAdapter") as factory:
                    adapter = factory.return_value
                    adapter.probe.return_value = "10.0.8"
                    adapter.run_erc.return_value = RunReport("erc", status="passed")
                    adapter.run_drc.return_value = RunReport("drc", status=drc_status)
                    adapter.export_netlist.return_value = RunReport("netlist", status="exported", artifact=str(out / "project/net.xml"))
                    result = run_trial(engine, out, allow_model_call=True)
                    adapter.run_drc.assert_called_once_with(out / "project/design.kicad_pcb", schematic_parity=True)
                self.assertEqual(result["status"], "experimental_checks_passed" if drc_status == "passed" else "blocked")
                self.assertFalse(result["production_ready"])
                self.assertIn("summary.json", json.loads((out / "manifest.json").read_text()))

    def test_parity_flag_and_missing_schematic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "kicad.exe"
            exe.touch()
            board = root / "design.kicad_pcb"
            board.touch()
            calls = []
            def runner(args, **kwargs):
                calls.append(args)
                if args[-1] == "--version":
                    return subprocess.CompletedProcess(args, 0, "10.0.8", "")
                data = dict(kicad_version="10.0.8", violations=[], unconnected_items=[], schematic_parity=[], ignored_checks=[], included_severities=["error", "warning", "exclusion"])
                Path(args[args.index("--output") + 1]).write_text(json.dumps(data))
                return subprocess.CompletedProcess(args, 0, "", "")
            adapter = KiCadCLIAdapter(root, exe, runner=runner)
            self.assertEqual(adapter.run_drc(board, schematic_parity=True).status, "tool_error")
            board.with_suffix(".kicad_sch").touch()
            self.assertEqual(adapter.run_drc(board, schematic_parity=True).status, "passed")
            self.assertIn("--schematic-parity", calls[-1])
            adapter.run_drc(board)
            self.assertNotIn("--schematic-parity", calls[-1])
