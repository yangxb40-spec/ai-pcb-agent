"""Structured candidate and electrical-budget tests, with no model invocation."""
import copy
import unittest

from pcb_agent.design.candidate import candidate_sha256, deterministic_candidate, validate_candidate
from pcb_agent.design.knowledge import CONSTRAINTS, PARTS, electrical_budget
from pcb_agent.design.requirements import parse_request
from tests.test_design_requirements import ZH


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.request = parse_request(ZH, approved=True)
        self.candidate = deterministic_candidate(self.request)

    def assert_rejected(self, candidate):
        with self.assertRaises(ValueError):
            validate_candidate(candidate)

    def test_deterministic_candidate_is_not_model_observation(self):
        candidate = self.candidate
        self.assertEqual(candidate["mode"], "DETERMINISTIC")
        self.assertEqual(len(candidate["circuit"]["components"]), 5)
        self.assertEqual(len(candidate["circuit"]["nets"]), 4)
        self.assertEqual(candidate["request_sha256"], self.request["raw_sha256"])
        self.assertEqual(candidate_sha256(candidate), candidate_sha256(copy.deepcopy(candidate)))
        self.assertNotIn("MODEL_OBSERVED", candidate["mode"])

    def test_unapproved_request_cannot_generate(self):
        with self.assertRaises(ValueError):
            deterministic_candidate(parse_request(ZH))

    def test_component_identity_and_pin_mapping_are_closed(self):
        cases = []
        for ref, path, value in (
            ("D1", ("parts", "D1", "mpn"), "RC1206FR-07330RL"),
            ("R1", ("parts", "R1", "mpn"), "UNKNOWN"),
            ("D2", ("parts", "D2", "role"), "dc_input"),
        ):
            candidate = copy.deepcopy(self.candidate)
            target = candidate
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            cases.append((ref, candidate))
        for name, candidate in cases:
            with self.subTest(name=name):
                self.assert_rejected(candidate)
        for path, value in (
            (("circuit", "components", 0, "pins"), ["1", "3"]),
            (("circuit", "components", 1, "footprint"), "untrusted"),
            (("circuit", "components", 2, "value"), "BLUE"),
        ):
            candidate = copy.deepcopy(self.candidate)
            target = candidate
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(path=path):
                self.assert_rejected(candidate)

    def test_net_mapping_duplicate_and_missing_branch_rejected(self):
        cases = []
        candidate = copy.deepcopy(self.candidate)
        candidate["circuit"]["nets"] = candidate["circuit"]["nets"][:3]
        cases.append(("missing branch", candidate))
        candidate = copy.deepcopy(self.candidate)
        candidate["circuit"]["nets"][1]["endpoints"][2]["pin"] = "2"
        cases.append(("wrong polarity", candidate))
        candidate = copy.deepcopy(self.candidate)
        candidate["circuit"]["nets"][0]["name"] = "GND"
        cases.append(("duplicate net", candidate))
        candidate = copy.deepcopy(self.candidate)
        candidate["circuit"]["nets"][3]["endpoints"][0]["ref"] = "D1"
        cases.append(("shared resistor", candidate))
        for name, candidate in cases:
            with self.subTest(name=name):
                self.assert_rejected(candidate)

    def test_envelope_and_provenance_reject_unknown_fields(self):
        for target, value in (
            (self.candidate, {"unexpected": True}),
            (self.candidate["provenance"], {"self_verified": True}),
            (self.candidate["constraints"], {"copper_layers": 4}),
        ):
            candidate = copy.deepcopy(self.candidate)
            if target is self.candidate:
                candidate.update(value)
            elif target is self.candidate["provenance"]:
                candidate["provenance"].update(value)
            else:
                candidate["constraints"].update(value)
            with self.subTest(value=value):
                self.assert_rejected(candidate)

    def test_corrected_rmax_and_characteristic_current(self):
        budget = electrical_budget()
        self.assertAlmostEqual(budget["rmax_50c_ohm"], 334.13325)
        self.assertAlmostEqual(budget["current_estimate_50c_ma"], (4.75 - 2.2525) / 334.13325 * 1000)
        self.assertEqual(budget["current_estimates_evidence"], "CHARACTERISTIC_ONLY_NOT_GUARANTEED_LIMITS")
        self.assertEqual(budget["brightness_acceptance"], "UNKNOWN")
        self.assertLess(budget["maximum_current_ma_with_vf_between_zero_and_supply"],
                        PARTS["WP7113ID"]["absolute_max_forward_current_a"] * 1000)
        self.assertLess(budget["maximum_led_power_mw_by_power_transfer_bound"],
                        PARTS["WP7113ID"]["absolute_max_power_w"] * 1000)
        self.assertLess(budget["maximum_resistor_power_mw"], PARTS["RC1206FR-07330RL"]["power_w"] * 1000)
        self.assertFalse(CONSTRAINTS["production_ready"])


if __name__ == "__main__":
    unittest.main()
