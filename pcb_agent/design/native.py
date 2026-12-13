"""Deterministic native realization of an admitted dual-indicator Circuit v1 candidate.

No product design model is called here. Installed library source files are read-only;
all symbol instances, pad nets, board geometry and tracks are derived from validated
structured input plus this experiment's explicit deterministic layout policy.
"""
import json
from pathlib import Path
import re
import uuid

from pcb_agent import led_template
from pcb_agent.design.candidate import validate_candidate
from pcb_agent.design.knowledge import PARTS
from pcb_agent.ingest.kicad_sexpr import parse_sexpr
from pcb_agent.led_readback import children, one, point, val

NAME = "dual_indicator"
OUTLINE = ((95.0, 92.0), (145.0, 108.0))
PLACEMENT = {
    "J1": (100.0, 100.0),
    "R1": (110.0, 97.0),
    "D1": (118.0, 100.0),
    "R2": (130.0, 97.0),
    "D2": (138.0, 100.0),
}
SCHEMATIC_PLACEMENT = {
    "J1": (121.92, 53.34, 0),
    "R1": (83.82, 60.96, 0),
    "D1": (83.82, 78.74, 90),
    "R2": (158.75, 60.96, 0),
    "D2": (158.75, 78.74, 90),
}


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "r07-dual-indicator/" + key))


def xy(point_):
    return " ".join(f"{float(value):.12g}" for value in point_)


def component_map(candidate):
    return {part["ref"]: part for part in validate_candidate(candidate)["circuit"]["components"]}


def fields(candidate, ref):
    component = component_map(candidate)[ref]
    mpn = candidate["parts"][ref]["mpn"]
    result = {"Reference": ref, "Value": component["value"],
              "Footprint": component["footprint"], "MPN": mpn}
    if PARTS[mpn]["role"] == "current_limiting_resistor":
        result.update(Power=f'{PARTS[mpn]["power_w"]:g}W',
                      Tolerance=f'{PARTS[mpn]["tolerance"] * 100:g}%')
    return result


def net_map(candidate):
    return {(endpoint["ref"], endpoint["pin"]): net["name"]
            for net in candidate["circuit"]["nets"] for endpoint in net["endpoints"]}


def _source_symbol(library, mpn):
    # Extract only the admitted symbol; do not weaken the bounded parser for a full library.
    definition = led_template.symbol_def(library, PARTS[mpn]["symbol"])
    return parse_sexpr("(kicad_sym " + definition + ")")


def _source_footprint(library, mpn):
    family, name = PARTS[mpn]["footprint"].split(":")
    return parse_sexpr((library / "footprints" / (family + ".pretty") / (name + ".kicad_mod")).read_text(encoding="utf-8"))


def library_pins(library, mpn, angle=0):
    """Read actual pin origins, then apply the instance's KiCad Y-axis transform."""
    source = _source_symbol(library, mpn)
    definition = next((node for node in children(source, "symbol") if node[1] == PARTS[mpn]["symbol"]), None)
    if definition is None:
        raise ValueError("The admitted symbol is missing from the installed library")
    pins = {}
    for unit in children(definition, "symbol"):
        for pin in children(unit, "pin"):
            number = val(pin, "number")
            dx, dy, _ = point(pin, "at")
            if angle == 90:
                dx, dy = -dy, dx
            elif angle != 0:
                raise ValueError("Only the admitted 0/90 degree symbol rotations are supported")
            pins[number] = (dx, -dy)
    if set(pins) != set(PARTS[mpn]["pins"]):
        raise ValueError("Installed symbol pins differ from the admitted MPN knowledge")
    return pins


def symbol_instance(candidate, ref):
    mpn = candidate["parts"][ref]["mpn"]
    sym = PARTS[mpn]["symbol"]
    x, y, angle = SCHEMATIC_PLACEMENT[ref]
    props = []
    for index, (key, value) in enumerate(fields(candidate, ref).items()):
        hidden = "(hide yes)" if index > 1 else ""
        px, py = (x, y - 6 + index * 2.4) if ref == "J1" else (x - 8, y - 1.2 + index * 2.4)
        props.append(f'(property "{key}" "{value}" (at {px:g} {py:g} {angle}) {hidden}'
                     ' (effects (font (size 1.27 1.27))))')
    return f'''(symbol (lib_id "{sym}") (at {x:g} {y:g} {angle}) (unit 1)
      (in_bom yes) (on_board yes) (dnp no) (uuid "{uid(ref)}")
      {" ".join(props)}
      (pin "1" (uuid "{uid(ref + "1")}")) (pin "2" (uuid "{uid(ref + "2")}"))
      (instances (project "{NAME}" (path "/{uid("root")}" (reference "{ref}") (unit 1)))))'''


def schematic(library, candidate):
    component_map(candidate)
    symbols = {PARTS[candidate["parts"][ref]["mpn"]]["symbol"] for ref in PLACEMENT}
    rows = [f'''(kicad_sch (version 20260306) (generator "r07_dual_indicator")
      (uuid "{uid("root")}") (paper "A4")
      (title_block (title "5 V DC / Two independent red LED indicators") (rev "EXP01")
        (company "R07 EXPERIMENTAL DIGITAL PROTOTYPE") (comment 1 "Not qualified for production"))
      (lib_symbols''']
    rows.extend(led_template.symbol_def(library, symbol) for symbol in sorted(symbols))
    rows.append(")")
    labels = []
    nets = net_map(candidate)
    for ref, (x, y, angle) in SCHEMATIC_PLACEMENT.items():
        mpn = candidate["parts"][ref]["mpn"]
        for pin, (dx, dy) in library_pins(library, mpn, angle).items():
            point_ = (round(x + dx, 5), round(y + dy, 5))
            name = nets[ref, pin]
            labels.append((name, point_))
            rows.append(f'(label "{name}" (at {xy(point_)} 0) (effects (font (size 1.1 1.1))'
                        f' (justify left bottom)) (uuid "{uid("label-" + ref + "-" + pin)}"))')
    rows.append('(text "Two independent branches; each LED has its own 330 ohm series resistor" '
                f'(at 66 38 0) (effects (font (size 1.4 1.4))) (uuid "{uid("note")}"))')
    rows.extend(symbol_instance(candidate, ref) for ref in PLACEMENT)
    rows.append('(sheet_instances (path "/" (page "1"))))')
    return "\n".join(rows)


def _footprint(library, candidate, ref):
    mpn = candidate["parts"][ref]["mpn"]
    footprint = PARTS[mpn]["footprint"]
    family, name = footprint.split(":")
    raw = (library / "footprints" / (family + ".pretty") / (name + ".kicad_mod")).read_text(encoding="utf-8")
    raw = raw[raw.index('\n\t(layer "F.Cu")') + len('\n\t(layer "F.Cu")'):]
    raw = raw.replace('"Reference" "REF**"', f'"Reference" "{ref}"', 1)
    raw = raw.replace(f'"Value" "{name}"', f'"Value" "{fields(candidate, ref)["Value"]}"', 1)
    extras = [f'(property "{key}" "{value}" (at 0 0 0) (layer "F.Fab") (hide yes)'
              f' (uuid "{uid(ref + key)}") (effects (font (size 1 1) (thickness 0.15))))'
              for key, value in list(fields(candidate, ref).items())[3:]]
    nets = net_map(candidate)
    for pin in PARTS[mpn]["pins"]:
        start = raw.index(f'\n\t(pad "{pin}"')
        end = raw.index("\n\t)", start)
        raw = raw[:end] + f'\n\t\t(net "/{nets[ref, pin]}") (pintype "passive")' + raw[end:]
    count = iter(range(1000))

    def add_uuid(match):
        return match[1] + f'\n\t\t(uuid "{uid(ref + "fp" + str(next(count)))}")' + match[2]

    raw = re.sub(r'(\n\t\((?:fp_\w+|property|pad|point) .*?)(\n\t\))', add_uuid, raw, flags=re.S)
    return f'''(footprint "{footprint}" (layer "F.Cu") (uuid "{uid(ref + "pcb")}") (at {xy(PLACEMENT[ref])})
        (path "/{uid(ref)}") (sheetname "/") (sheetfile "{NAME}.kicad_sch")
        {" ".join(extras)}{raw}'''


def pad_positions(library, candidate):
    positions = {}
    for ref, origin in PLACEMENT.items():
        source = _source_footprint(library, candidate["parts"][ref]["mpn"])
        for pad in children(source, "pad"):
            dx, dy, *_ = point(pad, "at")
            positions[ref, pad[1]] = (round(origin[0] + dx, 5), round(origin[1] + dy, 5))
    return positions


def routes(library, candidate):
    """Route the validated four-net topology; coordinates come from actual library pads."""
    p = pad_positions(library, candidate)
    return {
        "+5V": ("F.Cu", [[p["J1", "1"], (100, 94), (128.5375, 94), p["R2", "1"]],
                         [(108.5375, 94), p["R1", "1"]]]),
        "LED_A1": ("F.Cu", [[p["R1", "2"], (120.54, 97), p["D1", "2"]]]),
        "LED_A2": ("F.Cu", [[p["R2", "2"], (140.54, 97), p["D2", "2"]]]),
        # The second return branch must go around D1's anode, not through its PTH barrel.
        "GND": ("B.Cu", [[p["J1", "2"], p["D1", "1"]],
                         [p["D1", "1"], (118, 102.5), (138, 102.5), p["D2", "1"]]]),
    }


def board(library, candidate):
    component_map(candidate)
    rows = ['''(kicad_pcb (version 20260206) (generator "r07_dual_indicator")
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
    rows.extend(_footprint(library, candidate, ref) for ref in PLACEMENT)
    rows.append(f'(gr_rect (start {xy(OUTLINE[0])}) (end {xy(OUTLINE[1])}) (stroke (width 0.05) (type solid))'
                f' (fill no) (layer "Edge.Cuts") (uuid "{uid("edge")}"))')
    for index, (x, y, text) in enumerate([(97, 105.5, "+5V"), (104, 105.5, "GND"),
                                         (108, 93.2, "330R x2"), (133, 105.5, "R07 / EXP01")]):
        rows.append(f'(gr_text "{text}" (at {x} {y} 0) (layer "F.SilkS")'
                    f' (uuid "{uid("silk" + str(index))}") (effects (font (size 0.9 0.9) (thickness 0.15))))')
    for net, (layer, paths) in routes(library, candidate).items():
        for path_index, points in enumerate(paths):
            for segment_index, (a, b) in enumerate(zip(points, points[1:])):
                rows.append(f'(segment (start {xy(a)}) (end {xy(b)}) (width 0.4) (layer "{layer}")'
                            f' (net "/{net}") (uuid "{uid(net + str(path_index) + "-" + str(segment_index))}"))')
    return "\n".join(rows) + "\n)"


def project():
    result = led_template.project()
    result["meta"]["filename"] = NAME + ".kicad_pro"
    result["sheets"] = [[uid("root"), "Root"]]
    return result


def generate(library, candidate, destination):
    validate_candidate(candidate)
    library = Path(library).resolve(strict=True)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("Native destination must be new and not a link")
    files = {NAME + ".kicad_sch": schematic(library, candidate),
             NAME + ".kicad_pcb": board(library, candidate),
             NAME + ".kicad_pro": json.dumps(project(), indent=2)}
    for table, kind in (("sym-lib-table", "symbol"), ("fp-lib-table", "footprint")):
        names = {PARTS[meta["mpn"]][kind].split(":")[0] for meta in candidate["parts"].values()}
        lines = (library / "template" / table).read_text(encoding="utf-8").splitlines()
        chosen = [line for line in lines if any(f'(name "{name}")' in line for name in names)]
        if len(chosen) != len(names):
            raise ValueError("Missing trusted library table entry")
        files[table] = "\n".join([*lines[:2], *chosen, ")"])
    destination.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        (destination / name).write_text(content.rstrip() + "\n", encoding="utf-8", newline="\n")
