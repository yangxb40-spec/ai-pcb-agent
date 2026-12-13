"""Versioned candidate envelope and electrical/topological checks around Circuit v1."""
import copy
import hashlib
import json
import re

from pcb_agent.models import Circuit
from pcb_agent.review import check_structure
from pcb_agent.design.knowledge import CONSTRAINTS, PARTS, electrical_budget


def canonical_bytes(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def deterministic_candidate(request):
    if request.get("status") != "PASS" or request.get("approved_experiment") != "R07-EXP-01-DUAL-LED":
        raise ValueError("Only the explicitly approved dual-LED request can generate a candidate")
    components = [
        {"ref": "J1", "value": "B2B-XH-A", "pins": ["1", "2"],
         "footprint": PARTS["B2B-XH-A"]["footprint"]},
    ]
    parts = {"J1": {"role": "dc_input", "mpn": "B2B-XH-A"}}
    nets = [{"name": "+5V", "endpoints": [{"ref": "J1", "pin": "1"}]},
            {"name": "GND", "endpoints": [{"ref": "J1", "pin": "2"}]}]
    for index in (1, 2):
        r, d = f"R{index}", f"D{index}"
        for ref, mpn, role in ((r, "RC1206FR-07330RL", "current_limiting_resistor"),
                               (d, "WP7113ID", "red_status_led")):
            knowledge = PARTS[mpn]
            components.append({"ref": ref, "value": knowledge["value"], "pins": ["1", "2"],
                               "footprint": knowledge["footprint"]})
            parts[ref] = {"role": role, "mpn": mpn}
        nets[0]["endpoints"].append({"ref": r, "pin": "1"})
        nets.append({"name": f"LED_A{index}", "endpoints": [{"ref": r, "pin": "2"}, {"ref": d, "pin": "2"}]})
        nets[1]["endpoints"].append({"ref": d, "pin": "1"})
    candidate = {
        "schema": "r07-design-candidate/v1",
        "mode": "DETERMINISTIC",
        "request_sha256": request["raw_sha256"],
        "circuit": {"schema_version": 1, "name": "R07 dual independent LED indicators",
                    "components": components, "nets": nets},
        "parts": parts,
        "constraints": copy.deepcopy(CONSTRAINTS),
        "provenance": {"provider": "deterministic-dual-led", "provider_version": "1",
                       "knowledge_schema": "r07-low-voltage-knowledge/v1",
                       "request_sha256": request["raw_sha256"]},
        "production_ready": False,
    }
    return validate_candidate(candidate)


def _object(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        raise ValueError("Candidate object has missing or unexpected fields")
    return value


def validate_candidate(candidate):
    _object(candidate, ("schema", "mode", "request_sha256", "circuit", "parts", "constraints", "provenance",
                        "production_ready"))
    if candidate["schema"] != "r07-design-candidate/v1" or candidate["mode"] not in ("DETERMINISTIC", "MOCK", "MODEL_OBSERVED"):
        raise ValueError("Unsupported candidate schema or observation mode")
    if candidate["production_ready"] is not False or not re.fullmatch(r"[0-9a-f]{64}", candidate["request_sha256"]):
        raise ValueError("Invalid candidate identity or production flag")
    circuit = Circuit.from_dict(candidate["circuit"])
    structural = check_structure(circuit)
    if structural:
        raise ValueError("Circuit structure rejected: " + "; ".join(structural))
    constraints = candidate["constraints"]
    if constraints != CONSTRAINTS:
        raise ValueError("Candidate constraints are outside the approved experiment")
    _object(candidate["provenance"], ("provider", "provider_version", "knowledge_schema", "request_sha256"),
            ("model", "prompt_sha256", "response_sha256", "observed_at"))
    provenance = candidate["provenance"]
    if provenance["request_sha256"] != candidate["request_sha256"]:
        raise ValueError("Candidate provenance does not match the request")
    if any(not isinstance(provenance[key], str) or not provenance[key].strip()
           for key in ("provider", "provider_version", "knowledge_schema")):
        raise ValueError("Missing candidate provider provenance")
    parts = candidate["parts"]
    if not isinstance(parts, dict) or set(parts) != {c.ref for c in circuit.components}:
        raise ValueError("Part knowledge must cover every component exactly once")
    for component in circuit.components:
        meta = _object(parts[component.ref], ("role", "mpn"))
        mpn = meta["mpn"]
        if not isinstance(mpn, str) or mpn not in PARTS or meta["role"] != PARTS[mpn]["role"]:
            raise ValueError("Unknown MPN or component role: " + component.ref)
        knowledge = PARTS[mpn]
        if (component.footprint != knowledge["footprint"] or component.value != knowledge["value"]
                or component.pins != tuple(knowledge["pins"])):
            raise ValueError("MPN, footprint or pin mapping mismatch: " + component.ref)
    refs = {c.ref: c for c in circuit.components}
    if set(refs) != {"J1", "R1", "D1", "R2", "D2"}:
        raise ValueError("The approved experiment requires two complete LED branches")
    if refs["J1"].value != "B2B-XH-A":
        raise ValueError("Unexpected input connector")
    nets = {n.name: {(e.ref, e.pin) for e in n.endpoints} for n in circuit.nets}
    expected = {
        "+5V": {("J1", "1"), ("R1", "1"), ("R2", "1")},
        "GND": {("J1", "2"), ("D1", "1"), ("D2", "1")},
        "LED_A1": {("R1", "2"), ("D1", "2")},
        "LED_A2": {("R2", "2"), ("D2", "2")},
    }
    if nets != expected:
        raise ValueError("Each LED needs an independent series resistor and a correct supply/return path")
    budget = electrical_budget()
    if (budget["maximum_current_ma_with_vf_between_zero_and_supply"] >= PARTS["WP7113ID"]["absolute_max_forward_current_a"] * 1000
            or budget["maximum_led_power_mw_by_power_transfer_bound"] >= PARTS["WP7113ID"]["absolute_max_power_w"] * 1000
            or budget["maximum_resistor_power_mw"] >= PARTS["RC1206FR-07330RL"]["power_w"] * 1000):
        raise ValueError("Electrical rating budget rejected")
    return candidate


def candidate_sha256(candidate):
    return hashlib.sha256(canonical_bytes(validate_candidate(candidate))).hexdigest()
