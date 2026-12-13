"""Candidate-driven native/XML readback, independent of the fixed three-part fixture."""
from collections import defaultdict
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from pcb_agent.design.candidate import validate_candidate
from pcb_agent.design.knowledge import PARTS
from pcb_agent.design import native
from pcb_agent.ingest.kicad_sexpr import parse_sexpr
from pcb_agent.led_readback import children, one, point, properties, require, unique, val


def expected_nets(candidate):
    return {"/" + net["name"]: sorted((endpoint["ref"], endpoint["pin"]) for endpoint in net["endpoints"])
            for net in candidate["circuit"]["nets"]}


def validate_xml(path, candidate):
    """Verify actual KiCad connectivity, physical identity and node multiplicity."""
    validate_candidate(candidate)
    doc = ET.parse(path)
    root = doc.getroot()
    require(root.tag == "export", "XML root")
    require(all(len(root.findall(key)) == 1 for key in ("components", "nets")), "XML blocks")
    components = {}
    for component in doc.findall("./components/comp"):
        ref = component.get("ref")
        require(ref not in components and ref in candidate["parts"], "XML component reference")
        components[ref] = component
        require(all(len(component.findall(key)) == 1 for key in ("fields", "libsource", "value", "footprint")),
                "XML component fields")
        found = unique((field.get("name"), field.text) for field in component.findall("./fields/field"))
        for name, value in native.fields(candidate, ref).items():
            actual = (component.findtext(name.lower()) if name in ("Value", "Footprint") else
                      None if name == "Reference" else found.get(name))
            if name != "Reference":
                require(actual == value, f"XML {ref}.{name}")
        source = component.find("libsource")
        require(source is not None and f'{source.get("lib")}:{source.get("part")}' ==
                PARTS[candidate["parts"][ref]["mpn"]]["symbol"], "XML symbol")
    require(set(components) == set(candidate["parts"]), "XML component set")
    nets = unique((net.get("name"), sorted((node.get("ref"), node.get("pin")) for node in net.findall("node")))
                  for net in doc.findall("./nets/net"))
    require(nets == expected_nets(candidate), "XML nets or duplicate nodes")
    for node in doc.findall("./nets/net/node"):
        if node.get("ref") in ("D1", "D2"):
            require(node.get("pinfunction") == {"1": "K_1", "2": "A_2"}[node.get("pin")], "XML LED polarity")
    return nets


def _parts(sch, candidate):
    kind = "footprint" if sch[0] == "kicad_pcb" else "symbol"
    result = unique((properties(node)["Reference"], node) for node in children(sch, kind))
    require(set(result) == set(candidate["parts"]), "physical component set")
    return result


def check_sheet(library, sch, candidate, parts):
    expected_labels = {}
    library_definitions = unique((node[1], node) for node in children(one(sch, "lib_symbols"), "symbol"))
    for ref, symbol in parts.items():
        mpn = candidate["parts"][ref]["mpn"]
        symbol_name = PARTS[mpn]["symbol"]
        require(val(symbol, "lib_id") == symbol_name and properties(symbol) == native.fields(candidate, ref), ref)
        require(sorted(pin[1] for pin in children(symbol, "pin")) == ["1", "2"], "symbol pin instances")
        require([val(symbol, key) for key in ("in_bom", "on_board", "dnp")] == ["yes", "yes", "no"], "excluded part")
        x, y, angle = point(symbol, "at")
        require((x, y, angle) == native.SCHEMATIC_PLACEMENT[ref] and not children(symbol, "mirror"), "symbol placement")
        pins = unique((val(pin, "number"), pin) for definition in children(library_definitions[symbol_name], "symbol")
                      for pin in children(definition, "pin"))
        require(set(pins) == {"1", "2"}, "embedded symbol pins")
        actual_offsets = {}
        for number, pin in pins.items():
            if ref in ("D1", "D2"):
                require(val(pin, "name") == {"1": "K", "2": "A"}[number], "LED polarity")
            dx, dy, _ = point(pin, "at")
            if angle == 90:
                dx, dy = -dy, dx
            actual_offsets[number] = (round(dx, 5), round(-dy, 5))
        require(actual_offsets == native.library_pins(library, mpn, angle), "installed symbol binding")
        for pin, (dx, dy) in actual_offsets.items():
            net = next(net["name"] for net in candidate["circuit"]["nets"]
                       if {"ref": ref, "pin": pin} in net["endpoints"])
            expected_labels["/" + net, (round(x + dx, 5), round(y + dy, 5))] = (ref, pin)
    labels = unique((("/" + node[1], point(node, "at")[:2]), node) for node in children(sch, "label"))
    require(set(labels) == set(expected_labels) and len(labels) == 10,
            "labels are not anchored to every real library pin")
    require(not children(sch, "wire"), "wire geometry is outside the local-label realization")
    return [{"net": name, "at": list(position)} for name, position in labels]


def _pad_signature(pad):
    return (pad[2], pad[3], point(pad, "at"), point(pad, "size"),
            float(val(pad, "drill")) if children(pad, "drill") else None,
            one(pad, "layers")[1:])


def check_board(library, pcb, candidate, parts):
    enabled = [node for node in one(pcb, "layers")[1:] if node[1].endswith(".Cu")]
    require(enabled == [["0", "F.Cu", "signal"], ["2", "B.Cu", "signal"]], "enabled copper")
    edge = one(pcb, "gr_rect")
    require(val(edge, "layer") == "Edge.Cuts" and point(edge, "start") == native.OUTLINE[0]
            and point(edge, "end") == native.OUTLINE[1], "outline")
    require(float(val(one(pcb, "general"), "thickness")) == 1.6, "thickness")
    layers = children(one(one(pcb, "setup"), "stackup"), "layer")
    stack = [(node[1], val(node, "type"), float(val(node, "thickness"))) for node in layers if children(node, "thickness")]
    require(stack == [("F.Mask", "Top Solder Mask", .01), ("F.Cu", "copper", .035),
                      ("dielectric 1", "core", 1.51), ("B.Cu", "copper", .035),
                      ("B.Mask", "Bottom Solder Mask", .01)] and len(layers) == 9, "physical stack")
    require(not children(pcb, "net"), "unexpected legacy net table")
    board_parts = _parts(pcb, candidate)
    pads = defaultdict(list)
    expected_routes = native.routes(library, candidate)
    for ref, footprint in board_parts.items():
        found_properties = properties(footprint)
        require(all(found_properties.get(key) == value for key, value in native.fields(candidate, ref).items()
                    if key != "Footprint"), "footprint properties")
        require(val(footprint, "path") == "/" + val(parts[ref], "uuid"), "cross-probe link")
        require(footprint[1] == PARTS[candidate["parts"][ref]["mpn"]]["footprint"], "footprint identifier")
        require(point(footprint, "at") == native.PLACEMENT[ref] and val(footprint, "layer") == "F.Cu", "placement")
        source = native._source_footprint(library, candidate["parts"][ref]["mpn"])
        source_pads = unique((pad[1], _pad_signature(pad)) for pad in children(source, "pad"))
        actual_pads = unique((pad[1], _pad_signature(pad)) for pad in children(footprint, "pad"))
        require(actual_pads == source_pads, "copied pads differ from installed footprint")
        require(one(footprint, "attr")[1:] == one(source, "attr")[1:], "assembly attributes")
        family, model = footprint[1].split(":")
        require(val(footprint, "model") == "${KICAD10_3DMODEL_DIR}/" + family + ".3dshapes/" + model + ".step", "model")
        x, y = point(footprint, "at")
        for pad in children(footprint, "pad"):
            dx, dy, *_ = point(pad, "at")
            pads[val(pad, "net")].append((ref, pad[1], round(x + dx, 5), round(y + dy, 5)))
    expected = expected_nets(candidate)
    require({name: sorted(node[:2] for node in values) for name, values in pads.items()} == expected, "pad nets")
    tracks = defaultdict(list)
    for segment in children(pcb, "segment"):
        net = val(segment, "net")
        require(net in pads and float(val(segment, "width")) == .4, "track")
        tracks[net].append((val(segment, "layer"), point(segment, "start"), point(segment, "end")))
    expected_tracks = {"/" + net: [(layer, a, b) for path in paths for a, b in zip(path, path[1:])]
                       for net, (layer, paths) in expected_routes.items()}
    require(tracks == expected_tracks, "tracks differ from candidate realization")
    for net, nodes in pads.items():
        route_points = {point for _, a, b in tracks[net] for point in (a, b)}
        require({(x, y) for _, _, x, y in nodes} <= route_points, "unrouted pad")
    require(not any(children(pcb, name) for name in ("via", "zone", "arc", "gr_line", "gr_arc")), "outside geometry scope")
    return {"copper": [row[1] for row in enabled], "stack_mm": stack, "pads_mm": pads,
            "tracks_mm": tracks, "outline_mm": [native.OUTLINE[1][0] - native.OUTLINE[0][0],
                                                native.OUTLINE[1][1] - native.OUTLINE[0][1]]}


def read_project(folder, candidate, library):
    folder, library = Path(folder), Path(library)
    validate_candidate(candidate)

    def load(name):
        path = folder / name
        require(path.is_file() and not path.is_symlink() and path.stat().st_size < 1024 * 1024,
                "missing or unexpected native file")
        return path.read_text(encoding="utf-8")

    for table, kind, variable, extension in (("sym", "symbol", "SYMBOL", ".kicad_sym"),
                                            ("fp", "footprint", "FOOTPRINT", ".pretty")):
        root = parse_sexpr(load(table + "-lib-table"))
        require(root[0] == table + "_lib_table", "library table")
        links = unique((val(node, "name"), val(node, "uri")) for node in children(root, "lib"))
        names = {PARTS[meta["mpn"]][kind].split(":")[0] for meta in candidate["parts"].values()}
        require(links == {name: "${KICAD10_" + variable + "_DIR}/" + name + extension for name in names}, "library links")
    pro = json.loads(load(native.NAME + ".kicad_pro"), object_pairs_hook=unique)
    require(pro == native.project() and not list(folder.glob("*.kicad_dru")), "rules/settings")
    sch, pcb = [parse_sexpr(load(native.NAME + ".kicad_" + kind)) for kind in ("sch", "pcb")]
    require(sch[0] == "kicad_sch" and pcb[0] == "kicad_pcb", "file type")
    require(val(sch, "version") == "20260306" and val(pcb, "version") == "20260206", "version")
    require(val(sch, "uuid") == pro["sheets"][0][0], "sheet identity")
    require(not any(children(sch, name) for name in ("sheet", "bus", "global_label", "hierarchical_label")), "scope")
    parts = _parts(sch, candidate)
    return {"parts": {ref: properties(node) for ref, node in parts.items()}, "rules": pro,
            "labels": check_sheet(library, sch, candidate, parts),
            **check_board(library, pcb, candidate, parts)}
