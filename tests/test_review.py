import unittest
from pcb_agent.models import Circuit, Component, Endpoint, Net
from pcb_agent.review import Finding, check_structure, review_structure, summarize_findings


class ReviewTests(unittest.TestCase):
    def _clean_circuit(self) -> Circuit:
        return Circuit(
            name="Clean test",
            components=(
                Component(ref="R1", value="1k", pins=("1", "2"), footprint="Resistor_SMD:R_0603"),
                Component(ref="J1", value="Conn", pins=("1", "2"), footprint="Connector:PinHeader_1x02"),
            ),
            nets=(
                Net(name="N1", endpoints=(Endpoint("R1", "1"), Endpoint("J1", "1"))),
                Net(name="N2", endpoints=(Endpoint("R1", "2"), Endpoint("J1", "2"))),
            ),
        )

    def test_clean_circuit_no_findings(self):
        findings = review_structure(self._clean_circuit())
        self.assertEqual(findings, [])
        self.assertEqual(check_structure(self._clean_circuit()), [])

    def test_missing_footprint_is_warning_and_keeps_legacy_pass(self):
        circuit = Circuit(
            name="No footprint",
            components=(
                Component(ref="R1", value="1k", pins=("1", "2"), footprint=""),
                Component(ref="J1", value="Conn", pins=("1", "2"), footprint="Connector:Hdr2"),
            ),
            nets=(
                Net(name="N1", endpoints=(Endpoint("R1", "1"), Endpoint("J1", "1"))),
                Net(name="N2", endpoints=(Endpoint("R1", "2"), Endpoint("J1", "2"))),
            ),
        )
        findings = review_structure(circuit)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].code, "MISSING_FOOTPRINT")
        self.assertEqual(findings[0].severity, "warning")
        self.assertEqual(findings[0].target, "R1")
        # Legacy API returns errors only
        self.assertEqual(check_structure(circuit), [])

    def test_duplicate_ref_does_not_overwrite_first_component_pins(self):
        circuit = Circuit(
            name="Dup ref",
            components=(
                Component(ref="R1", value="1k", pins=("1", "2"), footprint="FP1"),
                Component(ref="R1", value="2k", pins=("A", "B"), footprint="FP2"),
                Component(ref="J1", value="Conn", pins=("1", "2"), footprint="FP3"),
            ),
            nets=(
                Net(name="N1", endpoints=(Endpoint("R1", "1"), Endpoint("J1", "1"))),
                Net(name="N2", endpoints=(Endpoint("R1", "2"), Endpoint("J1", "2"))),
            ),
        )
        findings = review_structure(circuit)
        codes = [f.code for f in findings]
        self.assertIn("DUPLICATE_COMPONENT_REF", codes)
        # First R1's pins ("1", "2") must remain valid, no cascading UNKNOWN_ENDPOINT
        self.assertNotIn("UNKNOWN_ENDPOINT", codes)

    def test_distinguishes_same_net_duplicate_vs_cross_net_short(self):
        same_net_dup = Circuit(
            name="Same net dup",
            components=(
                Component(ref="R1", value="1k", pins=("1", "2"), footprint="FP1"),
                Component(ref="J1", value="Conn", pins=("1", "2"), footprint="FP2"),
            ),
            nets=(
                Net(
                    name="N1",
                    endpoints=(Endpoint("R1", "1"), Endpoint("R1", "1"), Endpoint("J1", "1")),
                ),
                Net(name="N2", endpoints=(Endpoint("R1", "2"), Endpoint("J1", "2"))),
            ),
        )
        same_codes = [f.code for f in review_structure(same_net_dup)]
        self.assertIn("DUPLICATE_ENDPOINT_IN_NET", same_codes)
        self.assertNotIn("PIN_CONNECTED_TO_MULTIPLE_NETS", same_codes)

        cross_net = Circuit(
            name="Cross net",
            components=(
                Component(ref="R1", value="1k", pins=("1", "2"), footprint="FP1"),
                Component(ref="J1", value="Conn", pins=("1", "2"), footprint="FP2"),
            ),
            nets=(
                Net(name="N1", endpoints=(Endpoint("R1", "1"), Endpoint("J1", "1"))),
                Net(name="N2", endpoints=(Endpoint("R1", "1"), Endpoint("J1", "2"))),
            ),
        )
        cross_codes = [f.code for f in review_structure(cross_net)]
        self.assertIn("PIN_CONNECTED_TO_MULTIPLE_NETS", cross_codes)
        self.assertNotIn("DUPLICATE_ENDPOINT_IN_NET", cross_codes)

    def test_unconnected_pin_warning(self):
        circuit = Circuit(
            name="Floating pin",
            components=(
                Component(ref="U1", value="IC", pins=("1", "2", "3"), footprint="SOIC-8"),
                Component(ref="J1", value="Conn", pins=("1", "2"), footprint="Hdr2"),
            ),
            nets=(
                Net(name="N1", endpoints=(Endpoint("U1", "1"), Endpoint("J1", "1"))),
                Net(name="N2", endpoints=(Endpoint("U1", "2"), Endpoint("J1", "2"))),
            ),
        )
        findings = review_structure(circuit)
        unconnected = [f for f in findings if f.code == "UNCONNECTED_PIN"]
        self.assertEqual(len(unconnected), 1)
        self.assertEqual(unconnected[0].severity, "warning")
        self.assertEqual(unconnected[0].target, "U1.3")
        self.assertEqual(check_structure(circuit), [])

    def test_summarize_findings_and_invalid_severity(self):
        summary = summarize_findings(review_structure(self._clean_circuit()))
        self.assertEqual(summary["structural_check"], "passed")
        self.assertEqual(summary["error_count"], 0)
        self.assertEqual(summary["warning_count"], 0)
        self.assertEqual(summary["erc"], "not_run")
        self.assertEqual(summary["drc"], "not_run")
        self.assertFalse(summary["production_ready"])

        with self.assertRaises(ValueError):
            Finding(code="X", severity="critical", message="bad")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
