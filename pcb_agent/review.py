"""Structural checks only; not electrical (ERC) or manufacturing (DRC) validation."""
from dataclasses import dataclass
from typing import Literal
from pcb_agent.models import Circuit

Severity = Literal["error", "warning"]
VALID_SEVERITIES = ("error", "warning")


@dataclass(frozen=True)
class Finding:
    code: str
    severity: Severity
    message: str
    target: str = ""

    def __post_init__(self) -> None:
        if self.severity not in VALID_SEVERITIES:
            raise ValueError(f"Unsupported finding severity: {self.severity!r}")

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "target": self.target,
        }


def review_structure(circuit: Circuit) -> list[Finding]:
    """Run deterministic structural checks on a v1 Circuit IR.

    Returns structured findings separated into 'error' and 'warning'.
    This performs graph/structural validation only and is NOT KiCad ERC/DRC.
    """
    findings: list[Finding] = []
    component_pins: dict[str, set[str]] = {}
    component_pin_order: list[tuple[str, tuple[str, ...]]] = []

    if not circuit.name.strip():
        findings.append(Finding(
            code="MISSING_CIRCUIT_NAME",
            severity="error",
            message="Missing circuit name",
            target="circuit",
        ))

    if not circuit.components:
        findings.append(Finding(
            code="NO_COMPONENTS",
            severity="error",
            message="No components",
            target="circuit",
        ))

    for comp in circuit.components:
        ref = comp.ref
        if not ref.strip():
            findings.append(Finding(
                code="EMPTY_COMPONENT_REF",
                severity="error",
                message=f"Empty component ref: {ref!r}",
                target=ref,
            ))
            continue

        if ref != ref.strip():
            findings.append(Finding(
                code="WHITESPACE_COMPONENT_REF",
                severity="error",
                message=f"Component ref has surrounding whitespace: {ref!r}",
                target=ref,
            ))

        if ref in component_pins:
            # Preserve the first component's pin table to avoid cascading false errors.
            findings.append(Finding(
                code="DUPLICATE_COMPONENT_REF",
                severity="error",
                message=f"Duplicate component ref: {ref}",
                target=ref,
            ))
            continue

        pin_list = comp.pins
        has_blank_pin = any(not p.strip() for p in pin_list)
        has_padded_pin = any(p != p.strip() for p in pin_list if p.strip())
        has_dup_pin = len(set(pin_list)) != len(pin_list)
        if not pin_list or has_blank_pin or has_dup_pin:
            findings.append(Finding(
                code="INVALID_PINS",
                severity="error",
                message=f"Invalid pins: {ref}",
                target=ref,
            ))
        elif has_padded_pin:
            findings.append(Finding(
                code="WHITESPACE_PIN",
                severity="error",
                message=f"Pin identifier has surrounding whitespace on component: {ref}",
                target=ref,
            ))

        valid_pins = tuple(dict.fromkeys(p for p in pin_list if p.strip()))
        component_pins[ref] = set(valid_pins)
        component_pin_order.append((ref, valid_pins))

        if not comp.footprint.strip():
            findings.append(Finding(
                code="MISSING_FOOTPRINT",
                severity="warning",
                message=f"Missing footprint: {ref}",
                target=ref,
            ))

    seen_nets: set[str] = set()
    pin_to_net: dict[tuple[str, str], str] = {}

    for net in circuit.nets:
        net_name = net.name
        if not net_name.strip():
            findings.append(Finding(
                code="EMPTY_NET_NAME",
                severity="error",
                message=f"Empty net name: {net_name!r}",
                target=net_name,
            ))
        elif net_name in seen_nets:
            findings.append(Finding(
                code="DUPLICATE_NET_NAME",
                severity="error",
                message=f"Duplicate net name: {net_name}",
                target=net_name,
            ))
        else:
            seen_nets.add(net_name)
            if net_name != net_name.strip():
                findings.append(Finding(
                    code="WHITESPACE_NET_NAME",
                    severity="error",
                    message=f"Net name has surrounding whitespace: {net_name!r}",
                    target=net_name,
                ))

        if len(net.endpoints) < 2:
            findings.append(Finding(
                code="NET_TOO_FEW_ENDPOINTS",
                severity="error",
                message=f"Net has fewer than two endpoints: {net_name}",
                target=net_name,
            ))

        net_seen_endpoints: set[tuple[str, str]] = set()
        for ep in net.endpoints:
            key = (ep.ref, ep.pin)
            target = f"{ep.ref}.{ep.pin}"
            if ep.ref not in component_pins or ep.pin not in component_pins[ep.ref]:
                findings.append(Finding(
                    code="UNKNOWN_ENDPOINT",
                    severity="error",
                    message=f"Unknown endpoint: {target}",
                    target=target,
                ))
                continue

            if key in net_seen_endpoints:
                findings.append(Finding(
                    code="DUPLICATE_ENDPOINT_IN_NET",
                    severity="error",
                    message=f"Duplicate endpoint in net {net_name}: {target}",
                    target=target,
                ))
                continue

            if key in pin_to_net:
                findings.append(Finding(
                    code="PIN_CONNECTED_TO_MULTIPLE_NETS",
                    severity="error",
                    message=(
                        f"Endpoint connected to multiple nets ({pin_to_net[key]} and {net_name}): "
                        f"{target}"
                    ),
                    target=target,
                ))
                continue

            net_seen_endpoints.add(key)
            pin_to_net[key] = net_name

    for ref, valid_pins in component_pin_order:
        for pin in valid_pins:
            if (ref, pin) not in pin_to_net:
                target = f"{ref}.{pin}"
                findings.append(Finding(
                    code="UNCONNECTED_PIN",
                    severity="warning",
                    message=f"Unconnected pin: {target}",
                    target=target,
                ))

    return findings


def summarize_findings(findings: list[Finding]) -> dict:
    """Return a JSON-serializable structural review summary."""
    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]
    return {
        "structural_check": "failed" if errors else "passed",
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": [f.message for f in errors],
        "warnings": [f.message for f in warnings],
        "findings": [f.to_dict() for f in findings],
        "erc": "not_run",
        "drc": "not_run",
        "production_ready": False,
    }


def check_structure(circuit: Circuit) -> list[str]:
    """Legacy v1 interface: returns structural error messages only."""
    return [f.message for f in review_structure(circuit) if f.severity == "error"]
