"""Strict, single-sheet readback for the R06 fixture only, not a general KiCad parser."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from pcb_agent import led_template as spec
from pcb_agent.ingest.kicad_sexpr import parse_sexpr
from pcb_agent.led_trial import check_topology


def require(ok, message):
    if not ok:
        raise ValueError(message)


def children(node, name):
    return [v for v in node if isinstance(v, list) and v and v[0] == name]


def one(node, name):
    values = children(node, name)
    require(len(values) == 1, "expected one " + name)
    return values[0]


def val(node, name):
    return one(node, name)[1]


def point(node, key):
    return tuple(map(float, one(node, key)[1:]))


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate {key}")
        result[key] = value
    return result


def properties(node):
    return unique((v[1], v[2]) for v in children(node, "property"))


def refs(nodes):
    result = unique((properties(n)["Reference"], n) for n in nodes)
    require(set(result) == {"D1", "J1", "R1"}, "physical parts")
    return result


def named_nets():
    return {"/+5V": [("J1", "1"), ("R1", "1")],
            "/LED_A": [("D1", "2"), ("R1", "2")],
            "/GND": [("D1", "1"), ("J1", "2")]}


def validate_xml(path):
    """Require physical identity and node multiplicity in adapter-validated XML."""
    require(check_topology(path), "R06-A topology")
    doc = ET.parse(path)
    root = doc.getroot()
    require(root.tag == "export", "XML root")
    require(all(len(root.findall(k)) == 1 for k in ("components", "nets")), "XML blocks")
    for c in doc.findall("./components/comp"):
        ref = c.get("ref")
        require(all(len(c.findall(k)) == 1 for k in ("fields", "libsource", "value", "footprint")),
                "XML component fields")
        fields = unique((f.get("name"), f.text) for f in c.findall("./fields/field"))
        for name, value in spec.fields(ref).items():
            if name in ("Value", "Footprint"):
                found = c.findtext(name.lower())
            elif name == "Reference":
                continue
            else:
                found = fields.get(name)
            require(found == value, f"XML {ref}.{name}")
        src = c.find("libsource")
        require(src is not None and f"{src.get('lib')}:{src.get('part')}" == spec.PARTS[ref][1],
                "XML symbol")
    nets = unique((n.get("name"), sorted((v.get("ref"), v.get("pin"))
                                          for v in n.findall("node")))
                  for n in doc.findall("./nets/net"))
    require(nets == named_nets(), "XML named nets or duplicate nodes")
    for node in doc.findall("./nets/net/node[@ref='D1']"):
        require(node.get("pinfunction") == {"1": "K_1", "2": "A_2"}[node.get("pin")],
                "XML LED pin function")
    return nets


def check_sheet(sch, parts):
    library = unique((s[1], s) for s in children(one(sch, "lib_symbols"), "symbol"))
    pins = {}
    for ref, sym in parts.items():
        name = val(sym, "lib_id")
        require(name == spec.PARTS[ref][1] and properties(sym) == spec.fields(ref), ref)
        require(sorted(p[1] for p in children(sym, "pin")) == ["1", "2"], "symbol pins")
        require([val(sym, k) for k in ("in_bom", "on_board", "dnp")] == ["yes", "yes", "no"],
                "excluded part")
        x, y, angle = point(sym, "at")
        require(angle in (0, 90) and not children(sym, "mirror"), "orientation")
        libpins = unique((val(p, "number"), p) for s in children(library[name], "symbol")
                         for p in children(s, "pin"))
        require(set(libpins) == {"1", "2"}, "library pins")
        for num, p in libpins.items():
            if ref == "D1":
                require(val(p, "name") == {"1": "K", "2": "A"}[num], "LED polarity")
            dx, dy, _ = point(p, "at")
            if angle == 90:
                dx, dy = -dy, dx
            pins[ref, num] = (round(x + dx, 5), round(y - dy, 5))
    wires = [tuple(tuple(map(float, p[1:])) for p in children(one(w, "pts"), "xy"))
             for w in children(sch, "wire")]
    require(Counter(wires) == Counter(spec.WIRES), "wire geometry")
    labels = unique(("/" + n[1], point(n, "at")[:2]) for n in children(sch, "label"))
    require(set(labels) == set(named_nets()), "labels")
    for name, nodes in named_nets().items():
        x, y = labels[name]
        reached = set()
        for a, b in wires:
            if min(a[0], b[0]) <= x <= max(a[0], b[0]) and min(a[1], b[1]) <= y <= max(a[1], b[1]):
                reached.update((a, b))
        for _ in wires:
            for a, b in wires:
                if a in reached or b in reached:
                    reached.update((a, b))
        require(sorted(n for n, p in pins.items() if p in reached) == nodes, name)
    return labels


def check_board(pcb, parts):
    enabled = [p for p in one(pcb, "layers")[1:] if p[1].endswith(".Cu")]
    require(enabled == [["0", "F.Cu", "signal"], ["2", "B.Cu", "signal"]], "enabled copper")
    copper = [p[1] for p in enabled]
    edge = one(pcb, "gr_rect")
    require(val(edge, "layer") == "Edge.Cuts" and point(edge, "start") == (100, 92)
            and point(edge, "end") == (129, 108), "outline")
    require(float(val(one(pcb, "general"), "thickness")) == 1.6, "thickness")
    layers = children(one(one(pcb, "setup"), "stackup"), "layer")
    stack = [(n[1], val(n, "type"), float(val(n, "thickness")))
             for n in layers if children(n, "thickness")]
    require(stack == [("F.Mask", "Top Solder Mask", .01), ("F.Cu", "copper", .035),
                      ("dielectric 1", "core", 1.51), ("B.Cu", "copper", .035),
                      ("B.Mask", "Bottom Solder Mask", .01)]
            and val(layers[4], "material") == "FR4" and len(layers) == 9, "physical stack")
    require(not children(pcb, "net"), "unexpected legacy net table")
    silk = [g[1] for g in children(pcb, "gr_text") if val(g, "layer") == "F.SilkS"]
    require(sorted(silk) == sorted(["+5V", "GND", "330R", "R06  /  01"]), "silkscreen")
    pads = defaultdict(list)
    geometry = {"J1": ((0, 2.5), (1.7, 2), 1), "D1": ((0, 2.54), (1.8, 1.8), .9),
                "R1": ((-1.4625, 1.4625), (1.125, 1.75), None)}
    for ref, fp in refs(children(pcb, "footprint")).items():
        props = properties(fp)
        for name, value in spec.fields(ref).items():
            require((fp[1] if name == "Footprint" else props.get(name)) == value, ref + name)
        require(val(fp, "path") == "/" + val(parts[ref], "uuid"), "cross-probe link")
        x, y = point(fp, "at")
        require((x, y) == spec.PARTS[ref][4] and val(fp, "layer") == "F.Cu", "placement")
        family, model = fp[1].split(":")
        require(val(fp, "model") == "${KICAD10_3DMODEL_DIR}/" + family + ".3dshapes/" +
                model + ".step", "model")
        offsets, size, drill = geometry[ref]
        require(one(fp, "attr")[1:] == ["through_hole" if drill else "smd"], "assembly attributes")
        for pad in children(fp, "pad"):
            pin = pad[1]
            require(pin in ("1", "2"), "pad number")
            dx, dy = point(pad, "at")
            require((dx, dy) == (offsets[int(pin)-1], 0) and point(pad, "size") == size, "pads")
            if drill:
                require(pad[2] == "thru_hole" and float(val(pad, "drill")) == drill
                        and one(pad, "layers")[1:] == ["*.Cu", "*.Mask"], "hole")
            else:
                require(pad[2] == "smd" and not children(pad, "drill")
                        and one(pad, "layers")[1:] == ["F.Cu", "F.Mask", "F.Paste"], "SMD")
            pads[val(pad, "net")].append((ref, pin, round(x + dx, 5), y))
    require({k: sorted(p[:2] for p in v) for k, v in pads.items()} == named_nets(), "pad nets")
    tracks = defaultdict(list)
    for seg in children(pcb, "segment"):
        net = val(seg, "net")
        require(net in pads and float(val(seg, "width")) == .4, "track")
        tracks[net].append((val(seg, "layer"), point(seg, "start"), point(seg, "end")))
    for net, ends in pads.items():
        layer, points = spec.ROUTES[net[1:]]
        require(tracks[net] == [(layer, a, b) for a, b in zip(points, points[1:])]
                and sorted(p[2:] for p in ends) == sorted((points[0], points[-1])), "route")
    return dict(copper=copper, stack_mm=stack, pads_mm=pads, tracks_mm=tracks, outline_mm=[29, 16])


def read_project(folder):
    folder = Path(folder)

    def load(name):
        path = folder / name
        require(path.is_file() and not path.is_symlink() and path.stat().st_size < 1024 * 1024,
                "missing or unexpected fixture file")
        return path.read_text(encoding="utf-8")

    for tab, index, root, ext in (("sym", 1, "SYMBOL", ".kicad_sym"),
                                  ("fp", 2, "FOOTPRINT", ".pretty")):
        table = parse_sexpr(load(tab + "-lib-table"))
        require(table[0] == tab + "_lib_table", "library table")
        links = unique((val(v, "name"), val(v, "uri")) for v in children(table, "lib"))
        names = {p[index].split(":")[0] for p in spec.PARTS.values()}
        require(links == {k: "$" + "{KICAD10_" + root + "_DIR}/" + k + ext for k in names},
                "library links")
    pro = json.loads(load("indicator.kicad_pro"), object_pairs_hook=unique)
    require(pro == spec.project() and not list(folder.glob("*.kicad_dru")), "rules/settings")
    sch, pcb = [parse_sexpr(load("indicator.kicad_" + kind))
                for kind in ("sch", "pcb")]
    require(sch[0] == "kicad_sch" and pcb[0] == "kicad_pcb", "file type")
    require(val(sch, "version") == "20260306" and val(pcb, "version") == "20260206", "version")
    require(val(sch, "uuid") == pro["sheets"][0][0], "sheet uuid")
    require(not any(children(sch, n) for n in ("sheet", "bus", "global_label", "hierarchical_label"))
            and not any(children(pcb, n) for n in ("via", "zone", "arc", "gr_line", "gr_arc")),
            "outside fixture scope")
    parts = refs(children(sch, "symbol"))
    return dict(parts={k: properties(v) for k, v in parts.items()}, rules=pro,
                labels=check_sheet(sch, parts), **check_board(pcb, parts))


if __name__ == "__main__":
    import sys
    print(json.dumps(read_project(sys.argv[1]), indent=2))
