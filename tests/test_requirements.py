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
        # Motor control triggers sensor/function accuracy question; verify English prompt text
        self.assertTrue(any("Confirm" in q.question for q in spec.open_questions))

    def test_english_ready_when_no_blocking_unknowns(self):
        spec = extract_requirements(
            "Build a 5V DC powered RP2040 board with 3.3V logic, 500mA budget, and SPI interface."
        )
        self.assertTrue(spec.ready_for_schematic)
        # Non-blocking unknowns still recorded as unknown, never zero/false
        self.assertIn("board_dimensions_mm", spec.unknown_fields)
        self.assertIn("layer_count", spec.unknown_fields)
        self.assertTrue(all(not q.blocking for q in spec.open_questions))

    def test_serialization_and_validation(self):
        spec = extract_requirements("设计 USB 供电的温度采集板")
        payload = spec.to_dict()
        self.assertEqual(payload["schema_version"], 1)
        self.assertIsInstance(payload["user_stated"], list)
        self.assertIsInstance(payload["inferred"], list)
        self.assertIsInstance(payload["unknown_fields"], list)
        self.assertIsInstance(payload["open_questions"], list)

        with self.assertRaises(ValueError):
            extract_requirements("   ")

        with self.assertRaises(ValueError):
            EvidenceItem(field="x", value="y", origin="guessed")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
