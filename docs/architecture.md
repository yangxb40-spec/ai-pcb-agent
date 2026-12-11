# Architecture v0.1

## Current execution

CLI -> MasterAgent -> deterministic Planner OR Circuit IR -> structural review.
EDAAdapter is an interface only. UnconfiguredEDA cannot generate a board.
Structural validation is not electrical verification.

## Planned milestones

1. Confirm structured hardware requirements and acceptance criteria.
2. Add configurable LLM provider and validated component knowledge.
3. Verify KiCad and MCP tool compatibility; implement explicit EDA adapter.
4. Generate schematic, execute ERC, and inspect results.
5. Add constrained placement/routing, DRC, and independent human review.
6. Add backend API and Web UI after the workflow is stable.

Future tool inputs must be validated and scoped to a project directory.
No automatic release of manufacturing files without verified checks and approval.

## Reference repositories (not vendored)

- https://github.com/Gordian-EDA/agent
- https://github.com/agribeacon/cursor-for-pcb
- https://github.com/HeyPCB/heypcb-mcp
- https://github.com/mixelpixx/KiCAD-MCP-Server
- https://github.com/yuanmk26/OpenPCB

Review source, license, API compatibility, and execution behavior before integration.
No claim of actual integration or compatibility is made in v0.1.
