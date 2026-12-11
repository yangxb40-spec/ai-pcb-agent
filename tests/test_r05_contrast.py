"""R05 cross-review regression: explicit contrastive exclusions."""
import unittest
from pcb_agent.requirements import extract_requirements


class ContrastExclusionTests(unittest.TestCase):
    def test_contrastive_exclusion_english_instead_of(self):
        self._assert_exclusion("Use SPI instead of UART.")

    def test_contrastive_exclusion_english_rather_than(self):
        self._assert_exclusion("Use SPI rather than UART.")

    def test_contrastive_exclusion_chinese(self):
        self._assert_exclusion("使用 SPI 而非 UART。")
        self._assert_exclusion("使用 SPI 而不是 UART。")

    def _assert_exclusion(self, clause):
        result = extract_requirements("12V DC RP2040 3.3V logic 500mA. " + clause)
        stated = {i.value for i in result.user_stated if i.field == "interface"}
        excluded = {i.value for i in result.excluded if i.field == "interface"}
        self.assertEqual(stated, {"SPI"})
        self.assertEqual(excluded, {"UART"})
        self.assertTrue(result.ready_for_schematic)
