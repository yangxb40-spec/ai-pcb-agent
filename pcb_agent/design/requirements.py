"""Fail-closed admission of the explicitly approved bilingual dual-LED request."""
import hashlib
import re

from pcb_agent.requirements import DeterministicRequirementExtractor


_PATTERNS = {
    "supply": (r"5\s*V(?:\s*DC)?\s*(?:±|\+/-)\s*5\s*%", "5V_DC_plus_minus_5_percent"),
    "ambient": (r"(?:0\s*(?:～|~|to)\s*50\s*(?:°C|℃|C))", "0_to_50_celsius"),
    "branches": (r"两个\s*红色\s*独立\s*状态指示\s*支路|two\s+(?:red\s+)?independent\s+(?:red\s+)?status\s+indicator\s+branches",
                 "two_independent_red_status_indicator_branches"),
    "input": (r"共用\s*正确极性\s*两针\s*直流输入|shared\s+(?:correctly\s+)?polarized\s+two[\s-]*pin\s+DC\s+input",
              "shared_correct_polarity_two_pin_dc_input"),
    "current_limiting": (r"两个\s*支路\s*各自\s*限流|each\s+branch\s+(?:has\s+)?(?:its\s+own\s+)?(?:series\s+)?current\s+limiting",
                         "one_series_current_limiter_per_branch"),
    "layers": (r"两层\s*板|2[\s-]*layer\s+(?:PCB|board)", "two_copper_layers"),
    "reverse_connection": (r"禁止\s*反接|reverse\s+connection\s+(?:is\s+)?forbidden", "reverse_connection_forbidden"),
}


def parse_request(text, *, approved=False):
    """Return evidence and questions; approval is explicit and never inferred from text."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Design request must be a non-empty string")
    raw = text.strip()
    generic = DeterministicRequirementExtractor().extract(raw)
    evidence = []
    missing = []
    for field, (pattern, value) in _PATTERNS.items():
        match = re.search(pattern, raw, re.IGNORECASE)
        if match:
            evidence.append({"field": field, "value": value, "origin": "user_stated",
                             "evidence": match.group(0)})
        else:
            missing.append(field)
    unsupported_fields = {"mcu_or_compute", "functional_block", "interface", "logic_voltage",
                          "board_dimensions_mm", "current_or_power_budget"}
    unsupported = sorted({item.field for item in generic.user_stated if item.field in unsupported_fields})
    conflicts = [item.to_dict() for item in generic.conflicts]
    questions = [{"code": "MISSING_APPROVED_CONSTRAINT", "field": field,
                  "next_action": "Clarify the exact approved dual-LED experiment constraint"}
                 for field in missing]
    questions += [{"code": "UNSUPPORTED_REQUEST_FIELD", "field": field,
                   "next_action": "Keep the request inside the admitted low-voltage experiment"}
                  for field in unsupported]
    conflict_fields = {item["field"] for item in conflicts}
    questions += [{"code": "UNRESOLVED_REQUIREMENT_CONFLICT", "field": item.field,
                   "next_action": "Resolve the conflict before generation"}
                  for item in generic.open_questions if item.blocking and item.field in conflict_fields]
    if not approved:
        questions.append({"code": "EXPERIMENT_APPROVAL_REQUIRED", "field": "approval",
                          "next_action": "Use --approve-r07-experiment only for the exact authorized experiment"})
    status = "PASS" if not questions else "REVIEW_REQUIRED" if not missing and not unsupported and not conflicts else "FAIL"
    return {
        "schema": "r07-dual-led-request/v1",
        "status": status,
        "mode": "DETERMINISTIC_REQUIREMENTS",
        "raw_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "approved_experiment": "R07-EXP-01-DUAL-LED" if approved else None,
        "evidence": evidence,
        "generic_conflicts": conflicts,
        "unknown_or_unsupported": sorted(set(missing + unsupported)),
        "questions": questions,
        "model_observation": "NOT_REQUESTED_AND_NOT_AUTHORIZED",
        "production_ready": False,
    }
