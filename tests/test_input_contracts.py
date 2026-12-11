import copy
import json
from pathlib import Path
import unittest

from pcb_agent.models import Circuit
from pcb_agent.data_gate import summarize

ROOT = Path(__file__).resolve().parents[1]

def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))

class InputContractTests(unittest.TestCase):
    def test_circuit_rejects_bool_and_float_versions(self):
        for version in (True, 1.0, "1", 2):
            with self.subTest(version=version), self.assertRaises(ValueError):
                Circuit.from_dict(dict(load("examples/demo_circuit.json"), schema_version=version))

    def test_circuit_rejects_non_object(self):
        with self.assertRaises(ValueError):
            Circuit.from_dict([])

    def test_circuit_rejects_string_pins(self):
        data = load("examples/demo_circuit.json")
        data["components"][0]["pins"] = "12"
        with self.assertRaises(ValueError):
            Circuit.from_dict(data)

    def test_circuit_rejects_invalid_pin_types(self):
        data = load("examples/demo_circuit.json")
        data["components"][0]["pins"] = [1, 2]
        with self.assertRaises(ValueError):
            Circuit.from_dict(data)

    def test_circuit_rejects_extra_endpoint_fields(self):
        data = load("examples/demo_circuit.json")
        data["nets"][0]["endpoints"][0]["extra"] = 1
        with self.assertRaises(ValueError):
            Circuit.from_dict(data)

    def test_circuit_rejects_numeric_endpoint(self):
        data = load("examples/demo_circuit.json")
        data["nets"][0]["endpoints"][0]["pin"] = 1
        with self.assertRaises(ValueError):
            Circuit.from_dict(data)

    def test_circuit_rejects_padded_identifier(self):
        data = load("examples/demo_circuit.json")
        data["components"][0]["ref"] += " "
        with self.assertRaises(ValueError):
            Circuit.from_dict(data)

    def test_circuit_round_trip(self):
        circuit = Circuit.from_dict(load("examples/demo_circuit.json"))
        self.assertEqual(Circuit.from_dict(json.loads(json.dumps(circuit.to_dict()))), circuit)

    def test_manifest_rejects_bool_version(self):
        with self.assertRaises(ValueError):
            summarize(dict(load("data/seed_candidates.json"), schema_version=True))

    def test_manifest_rejects_non_object(self):
        with self.assertRaises(ValueError):
            summarize([])

    def test_manifest_rejects_unsafe_paths(self):
        for path in ("../board.sch", "/board.sch", "a/../b", r"a\board.sch",
                     "C:/board.sch", "a//b", "a/./b", "NUL.sch", "board.sch ",
                     "a.sch:stream"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                data = load("data/seed_candidates.json")
                data["candidates"][0]["example_files"] = [path]
                summarize(data)

    def test_manifest_rejects_case_colliding_paths(self):
        data = load("data/seed_candidates.json")
        data["candidates"][0]["example_files"] = ["Board.sch", "board.sch"]
        with self.assertRaises(ValueError):
            summarize(data)

    def test_manifest_rejects_invalid_enums(self):
        for key in ("license_status", "erc", "drc", "engineering_review", "format", "status"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                data = load("data/seed_candidates.json")
                data["candidates"][0][key] = "invalid"
                summarize(data)

    def test_manifest_rejects_invalid_family(self):
        data = load("data/seed_candidates.json")
        data["candidates"][0]["family"] = "Board A"
        with self.assertRaises(ValueError):
            summarize(data)

    def test_manifest_rejects_unapproved_rights(self):
        data = load("data/seed_candidates.json")
        data["candidates"][0]["rights"]["training"] = True
        with self.assertRaises(ValueError):
            summarize(data)

    def test_manifest_approval_is_not_training(self):
        data = load("data/seed_candidates.json")
        data["candidates"][0]["license_status"] = "approved"
        data["candidates"][0]["rights"]["training"] = True
        result = summarize(data)
        self.assertEqual(result["license_training_flags"], 1)
        self.assertEqual(result["training_ready_samples"], 0)
        self.assertFalse(result["training_performed"])
