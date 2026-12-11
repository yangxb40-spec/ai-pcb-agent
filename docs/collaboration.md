# ChatGPT / Gemini collaboration protocol

Status: workflow defined; Gemini has not been connected or executed by ChatGPT. The repository is the shared source of truth.

| Role | Responsibility |
| --- | --- |
| Human maintainer | authorizes work, resolves design tradeoffs, approves merges |
| ChatGPT | agent runtime, circuit IR, data pipeline, integration and tests |
| Gemini | independent review, alternative architecture, hardware/design and visual critique |
| KiCad | deterministic project parsing and ERC/DRC evidence |

The roles can be reassigned for an issue. Avoid two agents editing the same files at once.
For v0.2, ChatGPT owns data provenance and IR; Gemini should review those contracts and propose corrections in a separate branch or PR, not main.

## Handoff template

- Task and base commit
- Inputs and file ownership
- Proposed changes and rationale
- Test commands and observed results (not predicted results)
- Hardware and license risks
- Reviewer findings and disposition
- Human approval before merge

## First Gemini assignment (copy into Gemini or Gemini CLI)

Read https://github.com/yangxb40-spec/ai-pcb-agent and AGENTS.md.
Review the current Python circuit IR, planner, and hardware dataset policy.
Identify schema omissions and propose an independently testable design for requirement extraction and KiCad project ingestion.
Do not claim to have run ERC/DRC or trained a model. Do not commit to main; use a separate branch if authorized. Return a review with file references, test cases, and prioritised findings. Do not disclose credentials.
