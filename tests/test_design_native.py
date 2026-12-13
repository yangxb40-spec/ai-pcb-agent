"""Synthetic-library native realization tests; real KiCad evidence is separate."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from pcb_agent.design import native
from pcb_agent.design.candidate import deterministic_candidate
from pcb_agent.design.readback import expected_nets, read_project, validate_xml
from pcb_agent.design.requirements import parse_request
from tests.test_design_requirements import ZH


def make_library(root):
    library = root / "library"
    for family, definitions in {
        "Device": {
            "R": [("1", "passive", "1", "0 3.81 270"), ("2", "passive", "2", "0 -3.81 90")],
            "LED": [("1", "passive", "K", "0 2.54 270"), ("2", "passive", "A", "0 -2.54 90")],
        },
        "Connector_Generic": {"Conn_01x02": [("1", "passive", "Pin_1", "-5.08 0 0"),
                                               ("2", "passive", "Pin_2", "-5.08 -2.54 0")]},
    }.items():
        rows = []
        for name, pins in definitions.items():
            pin_rows = "".join(f'(pin passive line (at {position}) (length 2) (name "{pin_name}") (number "{number}"))'
                               for number, _, pin_name, position in pins)
            rows.append(f'\n\t(symbol "{name}" (symbol "{name}_0_1" {pin_rows})\n\t)')
        path = library / "symbols" / (family + ".kicad_sym")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('(kicad_sym (version 20231120) (generator "synthetic")' + "".join(rows) + "\n)", encoding="utf-8")
    footprints = {
        "Connector_JST": ("JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "through_hole", "1.7 2", "1", "thru_hole", ("0 0", "2.5 0"), "*.Cu", "*.Mask"),
        "Resistor_SMD": ("R_1206_3216Metric", "smd", "1.125 1.75", None, "smd", ("-1.4625 0", "1.4625 0"), "F.Cu", "F.Mask", "F.Paste"),
        "LED_THT": ("LED_D5.0mm", "through_hole", "1.8 1.8", "0.9", "thru_hole", ("0 0", "2.54 0"), "*.Cu", "*.Mask"),
    }
    for family, (name, attr, size, drill, kind, positions, *layers) in footprints.items():
        drill_text = f" (drill {drill})" if drill else ""
        pads = "".join(f'\n\t(pad "{index}" {kind} rect (at {position}) (size {size}){drill_text}'
                       f' (layers {" ".join(chr(34) + layer + chr(34) for layer in layers)})\n\t)' for index, position in enumerate(positions, 1))
        path = library / "footprints" / (family + ".pretty") / (name + ".kicad_mod")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'''(footprint "{name}"
\t(layer "F.Cu")
\t(property "Reference" "REF**" (at 0 -3 0) (layer "F.SilkS"))
\t(property "Value" "{name}" (at 0 3 0) (layer "F.Fab"))
\t(attr {attr}){pads}
\t(model "${{KICAD10_3DMODEL_DIR}}/{family}.3dshapes/{name}.step")
)''', encoding="utf-8")
        model = library / "3dmodels" / (family + ".3dshapes") / (name + ".step")
        model.parent.mkdir(parents=True, exist_ok=True)
        model.write_text("synthetic model", encoding="utf-8")
    for table, kind, variable, names, extension in (
        ("sym-lib-table", "symbol", "SYMBOL", ("Device", "Connector_Generic"), ".kicad_sym"),
        ("fp-lib-table", "footprint", "FOOTPRINT", tuple(footprints), ".pretty"),
    ):
        rows = "\n".join(f'\t(lib (name "{name}") (type "KiCad") (uri "${{KICAD10_{variable}_DIR}}/{name}{extension}"))'
                         for name in names)
        path = library / "template" / table
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("(" + table.replace("-", "_") + '\n\t(version 7)\n' + rows + "\n)", encoding="utf-8")
    return library


def xml_for_candidate(candidate):
    root = ET.Element("export")
    components = ET.SubElement(root, "components")
    for ref, meta in candidate["parts"].items():
        component = ET.SubElement(components, "comp", {"ref": ref})
        fields = native.fields(candidate, ref)
        ET.SubElement(component, "value").text = fields["Value"]
        ET.SubElement(component, "footprint").text = fields["Footprint"]
        fields_node = ET.SubElement(component, "fields")
        for key, value in fields.items():
            if key not in ("Reference", "Value", "Footprint"):
                ET.SubElement(fields_node, "field", {"name": key}).text = value
        library, part = native.PARTS[meta["mpn"]]["symbol"].split(":")
        ET.SubElement(component, "libsource", {"lib": library, "part": part})
    nets_node = ET.SubElement(root, "nets")
    for net, endpoints in expected_nets(candidate).items():
        node = ET.SubElement(nets_node, "net", {"name": net})
        for ref, pin in endpoints:
            attributes = {"ref": ref, "pin": pin}
            if ref in ("D1", "D2"):
                attributes["pinfunction"] = {"1": "K_1", "2": "A_2"}[pin]
            ET.SubElement(node, "node", attributes)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


class NativeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.library = make_library(self.root)
        self.request = parse_request(ZH, approved=True)
        self.candidate = deterministic_candidate(self.request)
        self.project = self.root / "project"

    def generate(self):
        native.generate(self.library, self.candidate, self.project)

    def test_five_part_candidate_drives_native_and_xml_readback(self):
        self.generate()
        result = read_project(self.project, self.candidate, self.library)
        self.assertEqual(set(result["parts"]), {"J1", "R1", "D1", "R2", "D2"})
        self.assertEqual(result["copper"], ["F.Cu", "B.Cu"])
        self.assertEqual(result["outline_mm"], [50, 16])
        self.assertEqual(len(result["labels"]), 10)
        xml = self.root / "netlist.xml"
        xml.write_bytes(xml_for_candidate(self.candidate))
        self.assertEqual(len(validate_xml(xml, self.candidate)), 4)
        self.assertEqual(native.xy((111.4625, 128.5375)), "111.4625 128.5375")
        self.assertNotEqual(native.uid("J1"), __import__("pcb_agent.led_template", fromlist=["uid"]).uid("J1"))

    def test_wrong_native_connection_is_rejected(self):
        self.generate()
        path = self.project / (native.NAME + ".kicad_pcb")
        raw = path.read_text(encoding="utf-8")
        # Isolate the D2 cathode pad, then corrupt only its board-side net mapping.
        footprint_start = raw.index('(footprint "LED_THT:LED_D5.0mm"', raw.index('(footprint "LED_THT:LED_D5.0mm"') + 1)
        pad_start = raw.index('\n\t(pad "1"', footprint_start)
        net_start = raw.index('(net "/GND")', pad_start)
        raw = raw[:net_start] + raw[net_start:].replace('(net "/GND")', '(net "/+5V")', 1)
        path.write_text(raw, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "pad nets"):
            read_project(self.project, self.candidate, self.library)

    def test_invalid_structured_change_never_generates_native(self):
        invalid = copy.deepcopy(self.candidate)
        invalid["circuit"]["nets"][1]["endpoints"][2]["pin"] = "2"
        with self.assertRaises(ValueError):
            native.generate(self.library, invalid, self.project)
        self.assertFalse(self.project.exists())


if __name__ == "__main__":
    unittest.main()
