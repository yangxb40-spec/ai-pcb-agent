"""Read back KiCad 10 outputs for the fixed R06 fixture. No fabrication action."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
import struct

from pcb_agent.led_readback import require, unique, named_nets
from pcb_agent.led_template import PARTS, fields, ROUTES


def read_bom(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = unique((r["Reference"], r) for r in csv.DictReader(stream))
    require(set(rows) == set(PARTS), "BOM references")
    for ref, row in rows.items():
        expected = dict(Power="", Tolerance="", QUANTITY="1")
        expected.update(fields(ref))
        require(row == expected, "BOM identity or quantity")
    return rows


def read_drill(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    require(lines[0] == "M48" and lines[-1] == "M30" and "METRIC" in lines
            and "G90" in lines and "G05" in lines, "Excellon format")
    tools = unique((t, float(d)) for t, d in re.findall(r"(T\d+)C([\d.]+)", "\n".join(lines)))
    hits = []
    tool = None
    for line in lines[lines.index("G05") + 1:-1]:
        if line in tools:
            tool = tools[line]
        else:
            m = re.fullmatch(r"X([\d.]+)Y-([\d.]+)", line)
            require(m and tool, "drill record")
            hits.append((float(m[1]), float(m[2]), tool))
    require(sorted(hits) == [(105, 100, 1), (107.5, 100, 1),
                             (122, 100, .9), (124.54, 100, .9)], "hole positions")
    return hits


def coordinates(text, op):
    return [(int(x) / 1e6, -int(y) / 1e6) for x, y in
            re.findall(r"^X(-?\d+)Y(-?\d+)D0[" + op + r"]\*$", text, re.M)]


def read_gerbers(folder):
    job = json.loads((folder / "indicator-job.gbrjob").read_text(encoding="utf-8"))
    info = job["GeneralSpecs"]
    require(info["LayerNumber"] == 2 and info["BoardThickness"] == 1.6, "job stack")
    require(info["Size"] == {"X": 29.05, "Y": 16.05}, "job bounds including stroke")
    files = unique((f["FileFunction"], f["Path"]) for f in job["FilesAttributes"])
    require(set(files) == {"Copper,L1,Top", "Copper,L2,Bot", "Profile", "Legend,Top",
                           "SolderMask,Top", "SolderMask,Bot", "SolderPaste,Top"},
            "Gerber functions")
    require(Counter(files.values()) == Counter(p.name for p in folder.glob("*.gbr")), "files")
    plots = {}
    for function, name in files.items():
        text = (folder / name).read_text(encoding="utf-8")
        # The KiCad job and its X2 files use different layer vocabulary.
        x2 = function.replace("SolderMask,", "Soldermask,").replace("SolderPaste,", "Paste,")
        if x2 == "Profile":
            x2 = "Profile,NP"
        require("%TF.FileFunction," + x2 + "*%" in text and "%MOMM*%" in text
                and "%FSLAX46Y46*%" in text and text.rstrip().endswith("M02*"), name)
        plots[function] = text
    require(coordinates(plots["Profile"], "12") == [(100, 92), (129, 92), (129, 108),
                                                      (100, 108), (100, 92)], "outline")
    require(coordinates(plots["Legend,Top"], "1"), "empty legend")
    positions = {("J1", "1"): (105, 100), ("J1", "2"): (107.5, 100),
                 ("D1", "1"): (122, 100), ("D1", "2"): (124.54, 100),
                 ("R1", "1"): (113.5375, 97), ("R1", "2"): (116.4625, 97)}
    holes = [p for (ref, _), p in positions.items() if ref != "R1"]
    smd = [p for (ref, _), p in positions.items() if ref == "R1"]
    for side, layer, copper, pads in (("Top", "F.Cu", "Copper,L1,Top", holes + smd),
                                       ("Bot", "B.Cu", "Copper,L2,Bot", holes)):
        plot = plots[copper]
        require(sorted(coordinates(plot, "3")) == sorted(pads), "copper pads")
        require(sorted(coordinates(plots["SolderMask," + side], "3")) == sorted(pads), "mask")
        nodes = re.findall(r"%TO.P,(\w+),(\d+)\*%\s+%TO.N,([^*]+)\*%", plot)
        expected = [(ref, pin, net) for net, pairs in named_nets().items()
                    for ref, pin in pairs if side == "Top" or ref != "R1"]
        require(sorted(nodes) == sorted(expected), "X2 pins")
        require([positions[r, pin] for r, pin, _ in nodes] == coordinates(plot, "3"),
                "pad flash order does not match X2 labels")
        route = [p for face, pts in ROUTES.values() if face == layer
                 for segment in zip(pts, pts[1:]) for p in segment]
        require(coordinates(plot, "12") == route and "C,0.400000*%" in plot, "Gerber route")
    require(sorted(coordinates(plots["SolderPaste,Top"], "3")) == smd, "paste pads")
    return {"job": info, "files": files, "profile_centerline_mm": [29, 16]}


def inspect(folder):
    folder = Path(folder)
    result = dict(bom=read_bom(folder / "indicator.csv"),
                  holes_mm=read_drill(folder / "drill/indicator.drl"),
                  gerbers=read_gerbers(folder / "gerber"))
    step = (folder / "indicator.step").read_text(encoding="utf-8", errors="strict")
    products = re.findall(r"= PRODUCT\('([^']+)'", step)
    require(step.startswith("ISO-10303-21;") and step.rstrip().endswith("END-ISO-10303-21;")
            and "MANIFOLD_SOLID_BREP" in step, "STEP structure")
    require({"indicator_PCB", "indicator_pad", "indicator_copper"} |
            {part[2].split(":")[1] for part in PARTS.values()} <= set(products), "STEP models")
    result["step_products"] = products
    png = (folder / "indicator.png").read_bytes()
    require(png.startswith(b"\x89PNG\r\n\x1a\n") and png[-8:-4] == b"IEND", "render")
    result["render_px"] = struct.unpack(">II", png[16:24])
    require(min(result["render_px"]) >= 900, "render dimensions")
    svg = (folder / "indicator.svg").read_text(encoding="utf-8")
    require(all(f"<desc>{s}</desc>" in svg for s in [*PARTS, "+5V", "GND", "330R"]),
            "PCB preview labels")
    for name in ("indicator.pdf", "pcb.pdf"):
        pdf = (folder / name).read_bytes()
        require(pdf.startswith(b"%PDF") and b"/Page" in pdf and b"%%EOF" in pdf[-128:], name)
    return result


if __name__ == "__main__":
    import sys
    print(json.dumps(inspect(sys.argv[1]), indent=2))
