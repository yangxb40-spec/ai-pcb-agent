"""Coordinator for the current offline workflows."""
from pcb_agent.agents.planner import plan
from pcb_agent.models import Circuit
from pcb_agent.review import check_structure
from pcb_agent.eda.adapter import EDAAdapter, UnconfiguredEDA

class MasterAgent:
    def __init__(self, eda: EDAAdapter | None = None):
        self.eda = eda if eda is not None else UnconfiguredEDA()

    def create_plan(self, requirement: str) -> dict:
        return plan(requirement)

    def validate(self, circuit: Circuit) -> dict:
        issues = check_structure(circuit)
        return {
            "structural_check": "failed" if issues else "passed",
            "issues": issues,
            "eda": self.eda.status(),
            "production_ready": False,
        }
