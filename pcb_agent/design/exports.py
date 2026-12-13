"""Candidate-driven readback of actual KiCad exports; no fabrication or release action."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
import struct

from pcb_agent.design import native
from pcb_agent.design.knowledge import PARTS
from pcb_agent.design.readback import expected_nets
from pcb_agent.led_exports import coordinates
from pcb_agent.led_readback import children, one, require, unique, val


def read_bom(path, candidate):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = unique((row["Reference"], row) for row in csv.DictReader(stream))
    require(set(rows) == set(candidate["parts"]), "BOM references")
    for ref, row in rows.items():
        expected = dict(Power="", Tolerance="", QUANTITY="1")
        expected.update(native.fields(candidate, ref))
        require(row == expected, "BOM identity or quantity")
    return rows


def _pad_data(library, candidate):
    origins = native.pad_positions(library, candidate)
    data = {}
    for ref in native.PLACEMENT:
        source = native._source_footprint(library, candidate["parts"][ref]["mpn"])
        for pad in children(source, "pad"):
            data[ref, pad[1]] = {"position": origins[ref, pad[1]], "smd": pad[2] == "smd",
                                 "drill": float(val(pad, "drill")) if children(pad, "drill") else None}
    return data


def read_drill(path, library, candidate):
    lines = path.read_text(encoding="utf-8").splitlines()
    require(lines[0] == "M48" and lines[-1] == "M30" and "METRIC" in lines
            and "G90" in lines and "G05" in lines, "Excellon format")
    tools = unique((tool, float(diameter)) for tool, diameter in re.findall(r"(T\d+)C([\d.]+)", "\n".join(lines)))
    hits, tool = [], None
    for line in lines[lines.index("G05") + 1:-1]:
        if line in tools:
            tool = tools[line]
        else:
            match = re.fullmatch(r"X([\d.]+)Y-([\d.]+)", line)
            require(match and tool, "drill record")
            hits.append((float(match[1]), float(match[2]), tool))
    expected = [(*data["position"], data["drill"]) for data in _pad_data(library, candidate).values()
                if data["drill"] is not None]
    require(sorted(hits) == sorted(expected), "hole positions and diameters")
    return hits


def read_gerbers(folder, library, candidate):
    job = json.loads((folder / (native.NAME + "-job.gbrjob")).read_text(encoding="utf-8"))
    info = job["GeneralSpecs"]
    require(info["LayerNumber"] == 2 and info["BoardThickness"] == 1.6, "job stack")
    require(info["Size"] == {"X": 50.05, "Y": 16.05}, "job bounds including stroke")
    files = unique((item["FileFunction"], item["Path"]) for item in job["FilesAttributes"])
    require(set(files) == {"Copper,L1,Top", "Copper,L2,Bot", "Profile", "Legend,Top",
                           "SolderMask,Top", "SolderMask,Bot", "SolderPaste,Top"}, "Gerber functions")
    require(Counter(files.values()) == Counter(path.name for path in folder.glob("*.gbr")), "files")
    plots = {}
    for function, name in files.items():
        text = (folder / name).read_text(encoding="utf-8")
        x2 = function.replace("SolderMask,", "Soldermask,").replace("SolderPaste,", "Paste,")
        if x2 == "Profile":
            x2 = "Profile,NP"
        require("%TF.FileFunction," + x2 + "*%" in text and "%MOMM*%" in text
                and "%FSLAX46Y46*%" in text and text.rstrip().endswith("M02*"), name)
        plots[function] = text
    (x1, y1), (x2, y2) = native.OUTLINE
    require(coordinates(plots["Profile"], "12") == [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)], "outline")
    require(coordinates(plots["Legend,Top"], "1"), "empty legend")
    pad_data = _pad_data(library, candidate)
    positions = {key: data["position"] for key, data in pad_data.items()}
    holes = [position for (ref, _), position in positions.items()
             if any(not data["smd"] for (r, _), data in pad_data.items() if r == ref)]
    smd = [position for (ref, _), position in positions.items() if pad_data[ref, _]["smd"]]
    for side, layer, copper, pads in (("Top", "F.Cu", "Copper,L1,Top", list(positions.values())),
                                      ("Bot", "B.Cu", "Copper,L2,Bot", holes)):
        plot = plots[copper]
        require(sorted(coordinates(plot, "3")) == sorted(pads), "copper pads")
        require(sorted(coordinates(plots["SolderMask," + side], "3")) == sorted(pads), "mask")
        nodes = re.findall(r"%TO.P,(\w+),(\d+)\*%\s+%TO.N,([^*]+)\*%", plot)
        expected = [(ref, pin, net) for net, pairs in expected_nets(candidate).items()
                    for ref, pin in pairs if side == "Top" or not pad_data[ref, pin]["smd"]]
        require(sorted(nodes) == sorted(expected), "X2 pins")
        require([positions[ref, pin] for ref, pin, _ in nodes] == coordinates(plot, "3"), "pad/X2 order")
        route = [point for face, paths in native.routes(library, candidate).values() if face == layer
                 for path in paths for segment in zip(path, path[1:]) for point in segment]
        require(coordinates(plot, "12") == route and "C,0.400000*%" in plot, "Gerber route")
    require(sorted(coordinates(plots["SolderPaste,Top"], "3")) == sorted(smd), "paste pads")
    return {"job": info, "files": files, "profile_centerline_mm": [50, 16]}


def inspect(folder, candidate, library):
    folder = Path(folder)
    result = {"bom": read_bom(folder / (native.NAME + ".csv"), candidate),
              "holes_mm": read_drill(folder / "drill" / (native.NAME + ".drl"), library, candidate),
              "gerbers": read_gerbers(folder / "gerber", library, candidate)}
    step = (folder / (native.NAME + ".step")).read_text(encoding="utf-8", errors="strict")
    products = re.findall(r"= PRODUCT\('([^']+)'", step)
    require(step.startswith("ISO-10303-21;") and step.rstrip().endswith("END-ISO-10303-21;")
            and "MANIFOLD_SOLID_BREP" in step, "STEP structure")
    models = {PARTS[meta["mpn"]]["footprint"].split(":")[1] for meta in candidate["parts"].values()}
    require({native.NAME + "_PCB", native.NAME + "_pad", native.NAME + "_copper"} | models <= set(products), "STEP models")
    result["step_products"] = products
    png = (folder / (native.NAME + ".png")).read_bytes()
    require(png.startswith(b"\x89PNG\r\n\x1a\n") and png[-8:-4] == b"IEND", "render")
    result["render_px"] = struct.unpack(">II", png[16:24])
    require(min(result["render_px"]) >= 900, "render dimensions")
    svg = (folder / (native.NAME + ".svg")).read_text(encoding="utf-8")
    require(all(f"<desc>{text}</desc>" in svg for text in [*candidate["parts"], "+5V", "GND", "330R x2"]), "preview labels")
    for name in (native.NAME + ".pdf", "pcb.pdf"):
        pdf = (folder / name).read_bytes()
        require(pdf.startswith(b"%PDF") and b"/Page" in pdf and b"%%EOF" in pdf[-128:], name)
    return result
