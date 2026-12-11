"""Offline candidate-manifest reporting; never grants rights or trains models."""
import argparse
import json
import re
from pathlib import Path

def summarize(data: dict) -> dict:
    if data.get("schema_version") != 1 or not isinstance(data.get("candidates"), list):
        raise ValueError("Expected candidate manifest schema version 1")
    seen = set()
    training_candidates = 0
    for record in data["candidates"]:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", record["repository"]):
            raise ValueError("Invalid repository")
        if not re.fullmatch(r"[a-f0-9]{40}", record["revision"]):
            raise ValueError("Expected pinned Git commit")
        key = (record["repository"].lower(), record["revision"])
        if key in seen:
            raise ValueError("Duplicate repository revision")
        seen.add(key)
        if not record["family"] or not record["example_files"]:
            raise ValueError("Missing board family or evidence paths")
        rights = record["rights"]
        if any(type(rights[k]) is not bool for k in ("retrieval", "training", "redistribution")):
            raise ValueError("Rights must be explicit booleans")
        # This is a candidate manifest only. Even an approved flag cannot
        # substitute for reviewed per-artifact provenance and check reports.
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
