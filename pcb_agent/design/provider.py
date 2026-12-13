"""Explicit provider contract; no network, executable or model implementation is implied."""
from dataclasses import dataclass
import hashlib
import json
import time
from typing import Protocol

from pcb_agent.design.candidate import canonical_bytes, validate_candidate


class ModelAdmissionBlocked(RuntimeError):
    pass


@dataclass
class ProviderBudget:
    maximum_calls: int = 3
    maximum_timeout_s: float = 300
    calls_used: int = 0

    def consume(self, timeout_s):
        if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or not 0 < timeout_s <= self.maximum_timeout_s:
            raise ValueError("Provider timeout is outside the admitted budget")
        if self.calls_used >= self.maximum_calls:
            raise ModelAdmissionBlocked("Provider call budget exhausted")
        self.calls_used += 1


class DesignModelProvider(Protocol):
    mode: str

    def identity(self) -> dict: ...

    def propose(self, sanitized_request: dict, *, timeout_s: float) -> dict: ...


class UnavailableModelProvider:
    mode = "BLOCKED"

    def identity(self):
        return {"name": "none", "version": "N/A", "source": "NO_AUTHORIZED_PRODUCT_DESIGN_MODEL"}

    def propose(self, sanitized_request, *, timeout_s):
        raise ModelAdmissionBlocked("No explicitly authorized and locally admitted product design model")


def invoke_provider(provider, sanitized_request, *, timeout_s=300, budget=None, authorized=False):
    """Invoke only an explicitly admitted provider; returned data is never executed."""
    if not authorized:
        raise ModelAdmissionBlocked("Model invocation requires separate explicit authorization and T0 admission")
    budget = budget or ProviderBudget()
    budget.consume(timeout_s)
    identity = provider.identity()
    if not isinstance(identity, dict) or set(identity) != {"name", "version", "source"}:
        raise ValueError("Provider identity must contain name, version and source")
    if any(not isinstance(value, str) or not value.strip() for value in identity.values()):
        raise ValueError("Provider identity values must be non-empty strings")
    mode = getattr(provider, "mode", None)
    if mode not in ("MOCK", "MODEL_OBSERVED"):
        raise ValueError("Provider observation mode must be explicit")
    started = time.monotonic()
    response = provider.propose(sanitized_request, timeout_s=timeout_s)
    elapsed = time.monotonic() - started
    if elapsed > timeout_s:
        raise TimeoutError("Provider exceeded the admitted timeout")
    if not isinstance(response, dict) or set(response) != {"candidate", "actual_cost"}:
        raise ValueError("Provider response must contain only candidate and actual_cost")
    if isinstance(response["actual_cost"], bool) or not isinstance(response["actual_cost"], (int, float)) or response["actual_cost"] < 0:
        raise ValueError("Provider actual_cost must be a non-negative number")
    raw = canonical_bytes(response["candidate"])
    if len(raw) > 1024 * 1024:
        raise ValueError("Provider candidate is too large")
    candidate = validate_candidate(response["candidate"])
    if candidate["mode"] != mode:
        raise ValueError("Candidate and provider observation modes differ")
    prompt_raw = canonical_bytes(sanitized_request)
    record = {
        "schema": "r07-model-invocation/v1",
        "mode": mode,
        "provider": identity,
        "prompt_sha256": hashlib.sha256(prompt_raw).hexdigest(),
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "duration_s": elapsed,
        "timeout_s": timeout_s,
        "calls_used": budget.calls_used,
        "actual_cost": response["actual_cost"],
        "production_ready": False,
    }
    return candidate, record, raw


def blocked_status():
    return {"gate": "R07-MODEL", "status": "BLOCKED", "calls": 0, "actual_cost": 0,
            "reason": "No additional product design model authorization or admitted local runtime",
            "next_action": "Authorize a specific local model, executable, weights/license, data boundary and cost before invocation",
            "production_ready": False}
