"""Deterministic baseline; no LLM calls."""
def plan(requirement: str) -> dict:
    if not requirement.strip():
        raise ValueError("Requirement must not be empty")
    steps = (
        ("requirements", "Extract and confirm constraints"),
        ("components", "Select and verify components and datasheets"),
        ("schematic", "Build circuit IR and schematic"),
        ("erc", "Run electrical rule check"),
        ("layout", "Place and route PCB"),
        ("drc", "Run design rule check"),
        ("review", "Obtain human engineering approval"),
    )
    return {
        "requirement": requirement.strip(),
        "mode": "deterministic_template",
        "tasks": [
            {"id": name, "description": desc, "status": "pending",
             "depends_on": [] if i == 0 else [steps[i-1][0]]}
            for i, (name, desc) in enumerate(steps)
        ],
        "production_ready": False,
    }
