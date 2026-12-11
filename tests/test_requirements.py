import unittest
from pcb_agent.requirements import (
    DeterministicRequirementExtractor,
    EvidenceItem,
    extract_requirements,
)


class RequirementsTests(unittest.TestCase):
    def test_chinese_usb_temp_board_extraction(self):
        spec = extract_requirements("设计一个 USB-C 供电的 ESP32-S3 温度采集板，带 I2C 接口，尺寸 50x30mm")
        self.assertEqual(spec.language, "mixed")
        self.assertEqual(spec.mode, "deterministic_rule_baseline")

        stated_fields = {(item.field, item.value) for item in spec.user_stated}
        self.assertIn(("power_input", "usb_c"), stated_fields)
        self.assertNotIn(("power_input", "usb"), stated_fields)
        self.assertIn(("mcu_or_compute", "ESP32-S3"), stated_fields)
        self.assertIn(("functional_block", "temperature_sensing"), stated_fields)
        self.assertIn(("interface", "I2C"), stated_fields)
        self.assertIn(("board_dimensions_mm", "50x30mm"), stated_fields)
        self.assertTrue(all(item.origin == "user_stated" for item in spec.user_stated))

        # Inferred items must be strictly separated from user_stated
        self.assertTrue(len(spec.inferred) >= 1)
        self.assertTrue(all(item.origin == "inferred" for item in spec.inferred))
        self.assertNotIn("logic_voltage", {i.field for i in spec.user_stated})

        # Unspecified mandatory constraints must appear in unknown_fields & open_questions
        self.assertIn("logic_voltage", spec.unknown_fields)
        self.assertIn("current_or_power_budget", spec.unknown_fields)
        self.assertIn("measurement_accuracy_and_sampling_rate", spec.unknown_fields)
        self.assertFalse(spec.ready_for_schematic)

    def test_english_complete_blocking_constraints(self):
        spec = DeterministicRequirementExtractor().extract(
            "Design a 12V DC powered STM32F4 motor controller with 3.3V logic, 2A peak current, "
            "CAN interface, 4-layer PCB, 80x60mm, -40 to 85C industrial grade."
        )
        self.assertEqual(spec.language, "en")
        self.assertEqual(spec.unknown_fields, ("measurement_accuracy_and_sampling_rate",))
        self.assertTrue(any("Confirm" in q.question for q in spec.open_questions))

    def test_english_ready_when_no_blocking_unknowns(self):
        spec = extract_requirements(
            "Build a 5V DC powered RP2040 board with 3.3V logic, 500mA budget, and SPI interface."
        )
        self.assertTrue(spec.ready_for_schematic)
        self.assertIn("board_dimensions_mm", spec.unknown_fields)
        self.assertIn("layer_count", spec.unknown_fields)
        self.assertTrue(all(not q.blocking for q in spec.open_questions))

    def test_english_negated_usb_not_promoted_to_power_input(self):
        spec = extract_requirements(
            "Do not use USB. Use 12V DC powered RP2040 with 3.3V logic, 500mA budget and SPI interface."
        )
        stated_power = [i.value for i in spec.user_stated if i.field == "power_input"]
        excluded_power = [i.value for i in spec.excluded if i.field == "power_input"]
        self.assertEqual(stated_power, ["12V DC"])
        self.assertEqual(excluded_power, ["usb"])
        self.assertEqual(spec.conflicts, ())
        self.assertTrue(spec.ready_for_schematic)

    def test_chinese_negated_usb_not_promoted_to_power_input(self):
        spec = extract_requirements(
            "不要使用 USB，采用 12V 供电，RP2040，3.3V 逻辑，500mA，SPI 接口。"
        )
        stated_power = [i.value for i in spec.user_stated if i.field == "power_input"]
        excluded_power = [i.value for i in spec.excluded if i.field == "power_input"]
        self.assertEqual(stated_power, ["12V"])
        self.assertEqual(excluded_power, ["usb"])
        self.assertEqual(spec.conflicts, ())
        self.assertTrue(spec.ready_for_schematic)

    def test_negated_only_power_input_stays_unknown_and_blocks(self):
        spec = extract_requirements("不要使用USB，RP2040，3.3V逻辑，500mA，SPI接口。")
        self.assertEqual([i for i in spec.user_stated if i.field == "power_input"], [])
        self.assertEqual([i.value for i in spec.excluded if i.field == "power_input"], ["usb"])
        self.assertIn("power_input", spec.unknown_fields)
        self.assertFalse(spec.ready_for_schematic)

    def test_direct_contradiction_blocks_schematic_readiness(self):
        spec = extract_requirements(
            "Use USB-C powered RP2040 with 3.3V logic, 500mA budget, SPI interface. Do not use USB."
        )
        self.assertTrue(len(spec.conflicts) >= 1)
        self.assertTrue(any(c.field == "power_input" for c in spec.conflicts))
        self.assertFalse(spec.ready_for_schematic)
        self.assertTrue(any(q.blocking and q.field == "power_input" for q in spec.open_questions))

    def test_ambiguous_multi_power_or_layer_conflict_blocks_readiness(self):
        spec = extract_requirements(
            "Use USB and 12V DC powered RP2040 with 3.3V logic, 500mA budget, SPI interface, 2-layer and 4-layer PCB."
        )
        conflict_fields = {c.field for c in spec.conflicts}
        self.assertIn("power_input", conflict_fields)
        self.assertIn("layer_count", conflict_fields)
        self.assertFalse(spec.ready_for_schematic)

    def test_serialization_and_validation(self):
        spec = extract_requirements("设计 USB 供电的温度采集板")
        payload = spec.to_dict()
        self.assertEqual(payload["schema_version"], 1)
        self.assertIsInstance(payload["user_stated"], list)
        self.assertIsInstance(payload["excluded"], list)
        self.assertIsInstance(payload["inferred"], list)
        self.assertIsInstance(payload["conflicts"], list)
        self.assertIsInstance(payload["unknown_fields"], list)
        self.assertIsInstance(payload["open_questions"], list)

        with self.assertRaises(ValueError):
            extract_requirements("   ")

        with self.assertRaises(ValueError):
            EvidenceItem(field="x", value="y", origin="guessed")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
