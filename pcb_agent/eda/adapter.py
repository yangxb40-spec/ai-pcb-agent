"""A deliberately unconfigured EDA implementation."""
from typing import Protocol
from pcb_agent.models import Circuit

class EDAAdapter(Protocol):
    def status(self) -> dict: ...
    def generate(self, circuit: Circuit) -> None: ...

class UnconfiguredEDA:
    def status(self) -> dict:
        return {"configured": False, "erc": "not_run", "drc": "not_run"}

    def generate(self, circuit: Circuit) -> None:
        raise NotImplementedError("No EDA engine configured")
