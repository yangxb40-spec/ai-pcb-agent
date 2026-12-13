"""Generate the fixed R06 LED fixture using installed KiCad 10 library data."""
import argparse
import json
from pathlib import Path
import re
import uuid


# MPN, symbol, footprint, value, board origin, schematic placement, pad nets
PARTS = {
    "J1": ("B2B-XH-A", "Connector_Generic:Conn_01x02",
           "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "B2B-XH-A",
           (105, 100), (132.08, 58.42, 0), ("+5V", "GND")),
    "R1": ("RC1206FR-07330RL", "Device:R", "Resistor_SMD:R_1206_3216Metric",
           "330", (115, 97), (83.82, 66.04, 0), ("+5V", "LED_A")),
    "D1": ("WP7113ID", "Device:LED", "LED_THT:LED_D5.0mm",
           "LED_RED", (122, 100), (83.82, 81.28, 90), ("GND", "LED_A")),
}
ERC = "footprint_filter four_way_junction simulation_model_issue single_global_label"
DRC = ("footprint_filters_mismatch footprint_type_mismatch missing_courtyard "
       "npth_inside_courtyard pth_inside_courtyard "
       "track_not_centered_on_via tuning_profile_track_geometries")
RULES = {"min_clearance": 0.2, "min_track_width": 0.2, "min_copper_edge_clearance": 0.5,
         "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25,
         "min_through_hole_diameter": 0.3, "min_silk_clearance": 0.1}
WIRES = (
    ((127, 58.42), (83.82, 58.42)), ((83.82, 58.42), (83.82, 62.23)),
    ((83.82, 69.85), (83.82, 77.47)), ((83.82, 85.09), (83.82, 88.9)),
    ((83.82, 88.9), (121.92, 88.9)), ((121.92, 88.9), (121.92, 60.96)),
    ((121.92, 60.96), (127, 60.96)),
)
LABELS = {"+5V": (83.82, 58.42), "LED_A": (83.82, 73.66), "GND": (101.6, 88.9)}
ROUTES = {
    "+5V": ("F.Cu", [(105, 100), (105, 98.5), (106.5, 97), (113.5375, 97)]),
    "LED_A": ("F.Cu", [(116.4625, 97), (123.54, 97), (124.54, 98), (124.54, 100)]),
    "GND": ("B.Cu", [(107.5, 100), (122, 100)]),
}


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "r06-led/" + key))


def xy(point):
    return " ".join(map(str, point))


def fields(ref):
    mpn, _, fp, value, *_ = PARTS[ref]
    result = {"Reference": ref, "Value": value, "Footprint": fp, "MPN": mpn}
    if ref == "R1":
        result.update(Power="0.25W", Tolerance="1%")
    return result


def symbol_def(lib, sym):
    family, name = sym.split(":")
    source = (lib / "symbols" / (family + ".kicad_sym")).read_text(encoding="utf-8")
    start = source.index('\n\t(symbol "' + name + '"')
    end = source.index("\n\t)", start) + 3
    return source[start:end].replace('"' + name + '"', '"' + sym + '"', 1)


def symbol(ref):
    _, sym, _, _, _, pos, _ = PARTS[ref]
    x, y, angle = pos
    props = []
    for i, (key, value) in enumerate(fields(ref).items()):
        hidden = "(hide yes)" if i > 1 else ""
        px, py = (x, y - 6 + 2.4 * i) if ref == "J1" else (x - 8, y - 1.2 + i * 2.4)
        props.append(f'(property "{key}" "{value}" (at {px:g} {py:g} {angle}) {hidden}'
                     ' (effects (font (size 1.27 1.27))))')
    return f'''(symbol (lib_id "{sym}") (at {xy(pos)}) (unit 1)
      (in_bom yes) (on_board yes) (dnp no) (uuid "{uid(ref)}")
      {" ".join(props)}
      (pin "1" (uuid "{uid(ref+"1")}")) (pin "2" (uuid "{uid(ref+"2")}"))
      (instances (project "indicator" (path "/{uid("root")}" (reference "{ref}") (unit 1)))))'''


def schematic(lib):
    rows = [f'''(kicad_sch (version 20260306) (generator "r06_led")
      (uuid "{uid("root")}") (paper "A5")
      (title_block (title "5 V DC   /   Red LED indicator") (rev "01")
        (company "R06     DIGITAL PROTOTYPE") (comment 1 "Not qualified for production"))
      (lib_symbols''']
    rows.extend(symbol_def(lib, part[1]) for part in PARTS.values())
    rows.append(")")
    for i, (a, b) in enumerate(WIRES):
        rows.append(f'(wire (pts (xy {xy(a)}) (xy {xy(b)})) (stroke (width 0) (type default))'
                    f' (uuid "{uid("wire"+str(i))}"))')
    for net, pos in LABELS.items():
        rows.append(f'(label "{net}" (at {xy(pos)} 0) (effects (font (size 1.27 1.27))'
                    f' (justify left bottom)) (uuid "{uid(net)}"))')
    for i, (x, y, size, text) in enumerate([
        (72, 39, 2.5, "01   /   DC INDICATOR"),
        (72, 45, 1.3, "5 V nominal   |   330 ohm, 1%, 0.25 W   |   WP7113ID"),
        (72, 99, 1.3, "J1   1 = +5 V    2 = GND      /      Observe polarity"),
    ]):
        rows.append(f'(text "{text}" (at {x} {y} 0) (effects (font (size {size} {size}))'
                    f' (justify left)) (uuid "{uid("note"+str(i))}"))')
    rows.extend(symbol(ref) for ref in PARTS)
    rows.append('(sheet_instances (path "/" (page "1"))))')
    return "\n".join(rows)


def footprint(lib, ref):
    mpn, _, fp, value, pos, _, nets = PARTS[ref]
    family, name = fp.split(":")
    path = lib / "footprints" / (family + ".pretty") / (name + ".kicad_mod")
    raw = path.read_text(encoding="utf-8")
    raw = raw[raw.index('\n\t(layer "F.Cu")') + len('\n\t(layer "F.Cu")'):]
    raw = raw.replace('"Reference" "REF**"', f'"Reference" "{ref}"', 1)
    raw = raw.replace(f'"Value" "{name}"', f'"Value" "{value}"', 1)
    extra = []
    for key, val in list(fields(ref).items())[3:]:
        extra.append(f'(property "{key}" "{val}" (at 0 0 0) (layer "F.Fab") (hide yes)'
                     f' (uuid "{uid(ref+key)}") (effects (font (size 1 1) (thickness 0.15))))')
    for pin, net in enumerate(nets, 1):
        start = raw.index(f'\n\t(pad "{pin}"')
        end = raw.index("\n\t)", start)
        raw = (raw[:end] + f'\n\t\t(net "/{net}") (pintype "passive")' + raw[end:])
    # Identifiers are local to this design. No edits to the installed libraries.
    count = iter(range(1000))

    def add_uuid(match):
        return match[1] + f'\n\t\t(uuid "{uid(ref+"fp"+str(next(count)))}")' + match[2]

    raw = re.sub(r'(\n\t\((?:fp_\w+|property|pad|point) .*?)(\n\t\))', add_uuid, raw, flags=re.S)
    return f'''(footprint "{fp}" (layer "F.Cu") (uuid "{uid(ref+"pcb")}") (at {xy(pos)})
        (path "/{uid(ref)}") (sheetname "/") (sheetfile "indicator.kicad_sch")
        {" ".join(extra)}{raw}'''


def board(lib):
    rows = ['''(kicad_pcb (version 20260206) (generator "r06_led")
    (general (thickness 1.6)) (paper "A4")
    (layers (0 "F.Cu" signal) (2 "B.Cu" signal)
      (13 "F.Paste" user) (15 "B.Paste" user) (5 "F.SilkS" user) (7 "B.SilkS" user)
      (1 "F.Mask" user) (3 "B.Mask" user) (25 "Edge.Cuts" user)
      (31 "F.CrtYd" user) (29 "B.CrtYd" user) (35 "F.Fab" user) (33 "B.Fab" user))
    (setup (stackup
      (layer "F.SilkS" (type "Top Silk Screen") (color "White"))
      (layer "F.Paste" (type "Top Solder Paste"))
      (layer "F.Mask" (type "Top Solder Mask") (color "Green") (thickness 0.01))
      (layer "F.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 1" (type "core") (thickness 1.51) (material "FR4"))
      (layer "B.Cu" (type "copper") (thickness 0.035))
      (layer "B.Mask" (type "Bottom Solder Mask") (color "Green") (thickness 0.01))
      (layer "B.Paste" (type "Bottom Solder Paste"))
      (layer "B.SilkS" (type "Bottom Silk Screen") (color "White")))
      (pad_to_mask_clearance 0))''']
    rows.extend(footprint(lib, ref) for ref in PARTS)
    rows.append('(gr_rect (start 100 92) (end 129 108) (stroke (width 0.05) (type solid))'
                f' (fill no) (layer "Edge.Cuts") (uuid "{uid("edge")}"))')
    for x, y, text in [(104.4, 105.5, "+5V"), (108.3, 105.5, "GND"),
                       (115.3, 101.5, "330R"), (120.2, 105.5, "R06  /  01")]:
        rows.append(f'(gr_text "{text}" (at {x} {y} 0) (layer "F.SilkS")'
                    f' (uuid "{uid(text)}") (effects (font (size 0.9 0.9) (thickness 0.15))))')
    for net, (layer, points) in ROUTES.items():
        for i, (p, q) in enumerate(zip(points, points[1:])):
            rows.append(f'(segment (start {xy(p)}) (end {xy(q)}) (width 0.4)'
                        f' (layer "{layer}") (net "/{net}") (uuid "{uid(net+str(i))}"))')
    return "\n".join(rows) + "\n)"


def project():
    def enable(names):
        return dict.fromkeys(names.split(), "error")

    return {
        "meta": {"filename": "indicator.kicad_pro", "version": 1},
        "erc": {"erc_exclusions": [], "rule_severities": enable(ERC)},
        "board": {"design_settings": {"rules": RULES, "drc_exclusions": [],
                                      "rule_severities": enable(DRC)}},
        "net_settings": {"meta": {"version": 3}, "classes": [
            {"name": "Default", "clearance": 0.2, "track_width": 0.4}]},
        "sheets": [[uid("root"), "Root"]],
    }


def generate(lib, dest):
    files = {"indicator.kicad_sch": schematic(lib), "indicator.kicad_pcb": board(lib),
             "indicator.kicad_pro": json.dumps(project(), indent=2)}
    for table, index in (("sym-lib-table", 1), ("fp-lib-table", 2)):
        names = {v[index].split(":")[0] for v in PARTS.values()}
        lines = (lib / "template" / table).read_text(encoding="utf-8").splitlines()
        chosen = [s for s in lines if any(f'(name "{n}")' in s for n in names)]
        if len(chosen) != len(names):
            raise ValueError(table)
        files[table] = "\n".join([*lines[:2], *chosen, ")"])
    dest.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (dest / name).write_text(data.rstrip() + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="installed share/kicad directory")
    parser.add_argument("destination", type=Path, help="must not exist")
    args = parser.parse_args()
    generate(args.library, args.destination)
