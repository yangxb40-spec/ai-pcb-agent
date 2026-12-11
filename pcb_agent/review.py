"""Structural checks only; not electrical or manufacturing validation."""
from pcb_agent.models import Circuit

def check_structure(circuit: Circuit) -> list[str]:
    errors: list[str] = []
    pins: dict[str, set[str]] = {}
    if not circuit.name.strip():
        errors.append("Missing circuit name")
    if not circuit.components:
        errors.append("No components")
    for c in circuit.components:
        if not c.ref.strip() or c.ref in pins:
            errors.append(f"Empty or duplicate component ref: {c.ref}")
        if not c.pins or any(not p.strip() for p in c.pins) or len(set(c.pins)) != len(c.pins):
            errors.append(f"Invalid pins: {c.ref}")
        pins[c.ref] = set(c.pins)
    names: set[str] = set()
    used: set[tuple[str, str]] = set()
    for n in circuit.nets:
        if not n.name.strip() or n.name in names:
            errors.append(f"Empty or duplicate net name: {n.name}")
        names.add(n.name)
        if len(n.endpoints) < 2:
            errors.append(f"Net has fewer than two endpoints: {n.name}")
        for e in n.endpoints:
            key = (e.ref, e.pin)
            if e.ref not in pins or e.pin not in pins[e.ref]:
                errors.append(f"Unknown endpoint: {e.ref}.{e.pin}")
            if key in used:
                errors.append(f"Repeated endpoint: {e.ref}.{e.pin}")
            used.add(key)
    return errors
