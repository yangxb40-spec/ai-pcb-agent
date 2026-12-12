# R06-pre — Deep project review (audit only)

## Intent and scope

Deliver a self-deployable AI PCB workstation that produces editable, verified engineering artifacts. Models, EDA tools, GitHub, knowledge bases and training are means, not ends. Keep the two frozen management mechanisms unchanged. Review based on current conversation, available archives and repository, not an exhaustive account-wide transcript export.

## Pinned evidence

main ceb43e966ba3b247bdcaa177e01bcfe8fe4fb64a; PR #2 7e4b805b30f55fc21c606533cc48a9da7f4e55c8; PR #3 81d3ded428fafb4a7140481fb399b4256a0dbf9e; PR #4 68b779844380b6982323462ce412a43cdcd7edf2; archive base 16fcca9192d4ed5fee6c5da91b9253f9d36b1268. Tested integrated tree ea69b7184b0d521f92c60abe837950c0d3900fd8. All 48 prior delivery manifest hashes matched. Existing Windows evidence: 78/78, 5.473 s, KiCad 10.0.8 actual ERC and DRC failed with findings; netlist export succeeded. New independent Linux Python 3.13.5 snapshot run: 78/78, 3.669 s; no KiCad installed. Never combine those counts or claim fresh ERC/DRC.

## Findings

- 14 core Python files / 1,645 physical lines; one 130-line verification script; nine test files / 845 lines; total 24 Python files / 2,620 lines.
- requirements.py 530 lines; ingest 390 lines; KiCad CLI 237; structural review 223; planner and orchestrator 44; remaining core 221.
- Product CLI exposes two commands (plan, validate); the separate EDA CLI exposes probe, erc, drc, netlist. plan returns seven pending tasks, not execution; validate defaults to unconfigured EDA. Requirement extraction is not wired into the planner. KiCad generation raises NotImplementedError. No demonstrated end-to-end automatic board generation.
- Candidate manifest: 4 candidates; 0 training flags and 0 admitted training samples. No corpus, training or deployed RAG demonstrated.
- Seven deliberately chosen semantic probes: one correct, six problematic (not a population error rate). USB-C 5V falsely conflicts; either/or MCU and current budgets mark ready; not-only SPI excludes SPI; negative UART followed by positive I2C excludes I2C; USB-C data-only falsely conflicts. SPI instead of UART correct. Preserve the deterministic parser as offline baseline; validate model-proposed structured constraints instead of indefinitely extending regex.
- Existing real fixture is a negative check case, with ignored rules and no schematic parity check. Positive clean fixture, actual generated schematic/board and manufacturing exports remain unproven.
- No project LICENSE file in the tested snapshot; clarify licensing before redistribution or vendoring.
- Current GitHub main is still the pre-integration baseline; PRs #2/#3 drafts, #4/#5 open. No merge is authorized by this review.

## Options and decision

Five representative options: (1) continue foundation-first, (2) template-based design for a narrow family, (3) reuse a local open-source schematic/PCB engine under a thin Python orchestrator, (4) use a hosted design MCP as core, (5) fork an existing complete design agent. Recommend option 3 with option 2 as fallback, subject to pinned version, license and local execution verification. No new dependency adopted yet.

Research references (documentation, not local integration tests):
- https://github.com/Gordian-EDA/agent — README documents local schematic compiler, placement/routing, KiCad checks and Apache-2.0.
- https://github.com/HeyPCB/heypcb-mcp — local bridge and hosted design operations; local bridge is not proof of fully self-hosted engine.
- https://docs.kicad.org/10.0/en/cli/cli.html — checks, exports and schematic parity flag.
- https://dev-docs.kicad.org/en/apis-and-binding/ipc-api/for-addon-developers/ — KiCad 9/10 IPC requires GUI; no headless IPC or schematic plugin support in those versions.
- https://github.com/freerouting/freerouting/blob/master/integrations/KiCad/README.md — documented DSN/SES workflow.

## Simplify the delivery path

Target one user-facing command (run) and one project directory, not additional generic agent framework; retain existing CLI entry points for compatibility. Three logical records: confirmed specification, native KiCad project, run evidence. Do not implement a second full schematic/board geometry database before demonstrated need. Preserve existing v1 IR and tests. One bounded design/repair loop, one evidence ZIP, one GitHub archive update. Frozen preflight and ZIP protocols remain unchanged. Current CLI surfaces: two product commands and four EDA subcommands; target one primary happy-path entry, not forced deletion. No fabricated 2–4x LOC reduction; only reduce code after behavioral comparison.

## Proposed R06

1. Freeze the experimental integrated baseline with explicit maintainer merge approval. Verify heads; no feature merge in audit.
2. Evaluate locally available Gordian against one owner-authored 5 V low-voltage indicator board (resistor, LED, connectors); compare native output, license, reproducibility and external service requirements. Use a deterministic template fallback if engine reuse fails.
3. Confirm structured constraints; generate or modify a real schematic; export authoritative netlist; generate PCB using one chosen engine; run real ERC, DRC, explicit parity, export BOM/Gerber/drill and preview. Run a clean positive and intentionally invalid negative case; keep engineering approval independent. Record actual artifacts and human interventions. No suppressed findings.
4. Only then extract necessary Runtime interfaces and build UI; postpone large corpus ingestion and fine-tuning until a baseline and measurable knowledge gaps exist.

## Review of uploaded generic prompt

Generic prompt assessment 8/12 (2/1/1/1/1/2): valuable direction, but exhaustive transcript and internet requirements, arbitrary 2–4x size goal and broad removal create scope/permission risks. Narrow audit brief 11/12 assessed before archive write, not a retroactively certified preflight for initial inspection. Retrospective 11/12: no feature changes, independent verification on a different OS, targeted probes; incomplete full history and lack of local KiCad limit conclusions. Questions: authorize experimental merges? approve local-engine-first architecture? approve minimal indicator board as first task? Preserve both frozen mechanisms. No other commitments, costs or external design uploads authorized.
