"""Offline candidate-manifest reporting; never grants rights or trains models."""
import argparse
import json
import re
from pathlib import Path

ENUMS = {
    "format": {"kicad", "kicad-legacy", "eagle"},
    "license_status": {"pending", "approved", "rejected"},
    "erc": {"not_run", "passed", "failed", "error"},
    "drc": {"not_run", "passed", "failed", "error"},
    "engineering_review": {"pending", "approved", "rejected"},
    "status": {"candidate", "quarantined", "rejected"},
}
RIGHTS = {"retrieval", "training", "redistribution"}

def _matches(value: object, pattern: str) -> bool:
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None

def _safe_path(value: object) -> bool:
    """Accept canonical, relative POSIX evidence paths safe for Windows too."""
    if not isinstance(value, str) or not value or re.search(r'[\\:<>"|?*\x00-\x1f\x7f]', value):
        return False
    for part in value.split("/"):
        if part in {"", ".", ".."} or part.endswith((" ", ".")):
            return False
        if part.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
            return False
    return True

def summarize(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Expected a manifest object")
    version = data.get("schema_version")
    if type(version) is not int or version != 1 or not isinstance(data.get("candidates"), list):
        raise ValueError("Expected candidate manifest schema version 1")
    seen = set()
    training_candidates = 0
    for record in data["candidates"]:
        if not isinstance(record, dict):
            raise ValueError("Expected candidate object")
        repo = record.get("repository")
        if not _matches(repo, r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+") or any(p in {".", ".."} for p in repo.split("/")):
            raise ValueError("Invalid repository")
        revision = record.get("revision")
        if not _matches(revision, r"[a-f0-9]{40}"):
            raise ValueError("Expected pinned Git commit")
        key = (repo.lower(), revision)
        if key in seen:
            raise ValueError("Duplicate repository revision")
        seen.add(key)
        if not _matches(record.get("family"), r"[a-z0-9][a-z0-9-]*"):
            raise ValueError("Invalid board family slug")
        paths = record.get("example_files")
        if not isinstance(paths, list) or not paths or not all(_safe_path(p) for p in paths):
            raise ValueError("Invalid evidence paths")
        if len({p.casefold() for p in paths}) != len(paths):
            raise ValueError("Duplicate or case-colliding evidence paths")
        for field, choices in ENUMS.items():
            value = record.get(field)
            if not isinstance(value, str) or value not in choices:
                raise ValueError(f"Invalid {field}")
        evidence = record.get("license_evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("Missing license evidence")
        rights = record.get("rights")
        if not isinstance(rights, dict) or rights.keys() != RIGHTS or any(type(v) is not bool for v in rights.values()):
            raise ValueError("Rights must be explicit booleans")
        if record["license_status"] != "approved" and any(rights.values()):
            raise ValueError("Unapproved licenses cannot grant rights")
        # A flag is not artifact-level evidence or approval to train.
        if record["license_status"] == "approved" and rights["training"] is True:
            training_candidates += 1
    return {"candidates": len(seen), "license_training_flags": training_candidates,
            "training_ready_samples": 0, "mode": "manifest_only",
            "training_performed": False}

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(summarize(json.loads(args.manifest.read_text(encoding="utf-8-sig"))), indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, f"Invalid manifest: {exc}\n")

if __name__ == "__main__":
    main()
