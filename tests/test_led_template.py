"""R06 fixture regressions. Synthetic inputs only, no tools or library install."""
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from pcb_agent import led_template as template
from pcb_agent.led_exports import read_bom, read_drill
from pcb_agent.led_readback import read_project, validate_xml
from pcb_agent.led_trial import check_topology


def symbol(_, name):
    pins = {
        "Device:LED": (("K", "-3.81 0 0"), ("A", "3.81 0 180")),
        "Device:R": (("", "0 3.81 270"), ("", "0 -3.81 90")),
        "Connector_Generic:Conn_01x02": (("Pin_1", "-5.08 0 0"), ("Pin_2", "-5.08 -2.54 0")),
    }
    body = "".join(f'(pin passive line (name "{s}") (at {pos}) (number "{i}"))'
                   for i, (s, pos) in enumerate(pins[name], 1))
    return f'(symbol "{name}" (symbol "unit" {body}))'


def footprint(_, ref):
    _, _, fp, _, pos, _, nets = template.PARTS[ref]
    attrs = "".join(f'(property "{n}" "{v}")' for n, v in template.fields(ref).items())
    geom = {"D1": (0, 2.54, "1.8 1.8", "(drill 0.9)"),
            "J1": (0, 2.5, "1.7 2", "(drill 1)"),
            "R1": (-1.4625, 1.4625, "1.125 1.75", "")}
    a, b, size, drill = geom[ref]
    kind = "thru_hole" if drill else "smd"
    attr = "through_hole" if drill else "smd"
    layers = '"*.Cu" "*.Mask"' if drill else '"F.Cu" "F.Mask" "F.Paste"'
    pads = "".join(f'(pad "{i}" {kind} (at {x} 0) (size {size}) {drill} '
                   f'(layers {layers}) (net "/{nets[i-1]}"))'
                   for i, x in enumerate((a, b), 1))
    model = "$" + "{KICAD10_3DMODEL_DIR}/" + fp.replace(":", ".3dshapes/") + ".step"
    return (f'(footprint "{fp}" (layer "F.Cu") (path "/{template.uid(ref)}") '
            f'(at {template.xy(pos)}) {attrs} (attr {attr}) {pads} (model "{model}"))')


class FixtureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "trial"
        tables = self.root / "template"
        tables.mkdir()
        for name, index, key, ext in (("fp", 2, "FOOTPRINT", ".pretty"),
                                      ("sym", 1, "SYMBOL", ".kicad_sym")):
            rows = [f"({name}_lib_table", "(version 7)"]
            prefix = "$" + "{KICAD10_" + key + "_DIR}/"
            for lib in sorted({v[index].split(":")[0] for v in template.PARTS.values()}):
                rows.append(f'(lib (name "{lib}") (uri "{prefix}{lib}{ext}"))')
            (tables / (name + "-lib-table")).write_text("\n".join(rows + [")"]), encoding="utf-8")
        with patch.object(template, "symbol_def", symbol), patch.object(template, "footprint", footprint):
            template.generate(self.root, self.folder)
        self.assertEqual(read_project(self.folder)["outline_mm"], [29, 16])

    def change(self, ext, before, after):
        path = self.folder / ("indicator.kicad_" + ext)
        text = path.read_text(encoding="utf-8")
        self.assertIn(before, text)
        path.write_text(text.replace(before, after, 1), encoding="utf-8")
        with self.assertRaises(ValueError):
            read_project(self.folder)

    def test_no_overwrite(self):
        with patch.object(template, "symbol_def", symbol), patch.object(template, "footprint", footprint):
            with self.assertRaises(FileExistsError):
                template.generate(self.root, self.folder)

    def test_wrong_led_polarity(self):
        self.change("sch", '(name "K")', '(name "A")')

    def test_wrong_power(self):
        self.change("pcb", '"0.25W"', '"0.1W"')

    def test_wrong_mpn(self):
        self.change("sch", '"WP7113ID"', '"OTHER"')

    def test_extra_copper(self):
        self.change("pcb", "(layers (0", '(layers (4 "In1.Cu" signal) (0')

    def test_wrong_stack(self):
        self.change("pcb", "thickness 1.51", "thickness 1.50")

    def test_drill(self):
        self.change("pcb", "(drill 0.9)", "(drill 0.6)")

    def test_open_return(self):
        self.change("pcb", "(end 122 100)", "(end 119 100)")

    def test_weakened_rule(self):
        self.change("pro", '"missing_courtyard": "error"', '"missing_courtyard": "ignore"')

    def test_parts_must_be_in_bom(self):
        self.change("pcb", "(attr smd)", "(attr smd exclude_from_bom)")

    def test_smd_paste(self):
        self.change("pcb", ' "F.Mask" "F.Paste"', ' "F.Mask"')

    def test_extra_rules(self):
        (self.folder / "indicator.kicad_dru").touch()
        with self.assertRaises(ValueError):
            read_project(self.folder)

    def test_misrouted_pad(self):
        self.change("pcb", '(net "/LED_A")', '(net "/GND")')


class OutputTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data"

    def example(self):
        root = ET.Element("export")
        components = ET.SubElement(root, "components")
        nets = ET.SubElement(root, "nets")
        by_name = {}
        for ref, part in template.PARTS.items():
            comp = ET.SubElement(components, "comp", ref=ref)
            lib, name = part[1].split(":")
            ET.SubElement(comp, "libsource", lib=lib, part=name)
            ET.SubElement(comp, "value").text = part[3]
            ET.SubElement(comp, "footprint").text = part[2]
            fields = ET.SubElement(comp, "fields")
            for key, val in template.fields(ref).items():
                ET.SubElement(fields, "field", name=key).text = val
            for pin, net in enumerate(part[-1], 1):
                if net not in by_name:
                    by_name[net] = ET.SubElement(nets, "net", name="/" + net)
                node = ET.SubElement(by_name[net], "node", ref=ref, pin=str(pin))
                if ref == "D1":
                    node.set("pinfunction", "K_1" if pin == 1 else "A_2")
        ET.ElementTree(root).write(self.path)
        self.assertEqual(len(validate_xml(self.path)), 3)
        return root

    def test_duplicate_node_legacy_blind_spot(self):
        root = self.example()
        net = root.find("nets/net")
        net.append(net.find("node"))
        ET.ElementTree(root).write(self.path)
        self.assertTrue(check_topology(self.path))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_xml(self.path)

    def test_xml_led_type_footprint_power(self):
        self.example()
        original = self.path.read_bytes()
        for key in [b"LED_RED", b"LED_D5.0mm", b"0.25W", b"RC1206FR-07330RL", b"A_2"]:
            with self.subTest(key=key):
                self.path.write_bytes(original.replace(key, b"wrong"))
                self.assertTrue(check_topology(self.path))
                with self.assertRaises(ValueError):
                    validate_xml(self.path)

    def test_bom_quantity(self):
        with self.path.open("w", encoding="utf-8", newline="") as stream:
            rows = csv.DictWriter(stream, [*template.fields("R1"), "QUANTITY"])
            rows.writeheader()
            for ref in template.PARTS:
                rows.writerow(dict(template.fields(ref), QUANTITY=1))
        self.assertEqual(len(read_bom(self.path)), 3)
        self.path.write_bytes(self.path.read_bytes().replace(b",1\r\n", b",2\r\n"))
        with self.assertRaises(ValueError):
            read_bom(self.path)

    def test_hole_positions(self):
        data = ("M48\nMETRIC\nT1C0.9\nT2C1.0\n%\nG90\nG05\nT1\nX122Y-100\n"
                "X124.54Y-100\nT2\nX105Y-100\nX107.5Y-100\nM30\n")
        self.path.write_text(data, encoding="utf-8")
        self.assertEqual(len(read_drill(self.path)), 4)
        self.path.write_text(data.replace("107.5", "107.54"), encoding="utf-8")
        with self.assertRaises(ValueError):
            read_drill(self.path)
