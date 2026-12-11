import copy
import json
import unittest
from pathlib import Path
from pcb_agent.data_gate import summarize

class DataGateTests(unittest.TestCase):
    def manifest(self):
        return json.loads((Path(__file__).resolve().parents[1] / "data/seed_candidates.json").read_text(encoding="utf-8"))

    def test_seed_quarantine(self):
        result = summarize(self.manifest())
        self.assertEqual(result["candidates"], 4)
        self.assertEqual(result["training_ready_samples"], 0)
        self.assertFalse(result["training_performed"])

    def test_approval_flag_not_training(self):
        data = self.manifest()
        data["candidates"][0]["license_status"] = "approved"
        data["candidates"][0]["rights"]["training"] = True
        result = summarize(data)
        self.assertEqual(result["license_training_flags"], 1)
        self.assertEqual(result["training_ready_samples"], 0)

    def test_duplicate_rejected(self):
        data = self.manifest()
        data["candidates"].append(copy.deepcopy(data["candidates"][0]))
        with self.assertRaises(ValueError):
            summarize(data)

    def test_unpinned_rejected(self):
        data = self.manifest()
        data["candidates"][0]["revision"] = "main"
        with self.assertRaises(ValueError):
            summarize(data)
