"""Command line entry point."""
import argparse
import json
from pathlib import Path
import sys
from pcb_agent.agents.orchestrator import MasterAgent
from pcb_agent.models import Circuit

def main() -> int:
    # Dispatch before the legacy parser so design options are not consumed as legacy options.
    if len(sys.argv) > 1 and sys.argv[1] == "design":
        from pcb_agent.design.workflow import main as design_main
        return design_main(sys.argv[2:])
    parser = argparse.ArgumentParser(prog="pcb_agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan").add_argument("requirement")
    sub.add_parser("validate").add_argument("circuit", type=Path)
    args = parser.parse_args()
    agent = MasterAgent()
    try:
        if args.command == "plan":
            result = agent.create_plan(args.requirement)
        else:
            data = json.loads(args.circuit.read_text(encoding="utf-8-sig"))
            result = agent.validate(Circuit.from_dict(data))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("structural_check") == "failed" else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(2, f"Invalid input: {exc}\n")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
