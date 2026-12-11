import json
from pathlib import Path
import unittest
from pcb_agent.agents.orchestrator import MasterAgent
from pcb_agent.models import Circuit
from pcb_agent.eda.adapter import UnconfiguredEDA

class CoreTests(unittest.TestCase):
    def example(self):
        path = Path(__file__).resolve().parents[1] / "examples/demo_circuit.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_plan(self):
        result = MasterAgent().create_plan("USB temperature board")
        self.assertEqual(len(result["tasks"]), 7)
        self.assertEqual(result["tasks"][1]["depends_on"], ["requirements"])
        self.assertFalse(result["production_ready"])
        self.assertTrue(all(t["status"] == "pending" for t in result["tasks"]))

    def test_empty_requirement(self):
        with self.assertRaises(ValueError):
            MasterAgent().create_plan(" ")

    def test_valid_example(self):
        result = MasterAgent().validate(Circuit.from_dict(self.example()))
        self.assertEqual(result["structural_check"], "passed")
        self.assertEqual(result["eda"]["erc"], "not_run")
        self.assertEqual(result["eda"]["drc"], "not_run")
        self.assertFalse(result["production_ready"])

    def test_unknown_pin(self):
        data = self.example()
        data["nets"][0]["endpoints"][0]["pin"] = "99"
        self.assertEqual(MasterAgent().validate(Circuit.from_dict(data))["structural_check"], "failed")

    def test_duplicate_endpoint(self):
        data = self.example()
        data["nets"][1]["endpoints"][0] = data["nets"][0]["endpoints"][0]
        self.assertEqual(MasterAgent().validate(Circuit.from_dict(data))["structural_check"], "failed")

    def test_schema_version(self):
        data = self.example()
        data["schema_version"] = 2
        with self.assertRaises(ValueError):
            Circuit.from_dict(data)

    def test_unconfigured_eda(self):
        with self.assertRaises(NotImplementedError):
            UnconfiguredEDA().generate(Circuit.from_dict(self.example()))

if __name__ == "__main__":
    unittest.main()
