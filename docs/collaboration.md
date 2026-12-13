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

## G04 — prospective Agent and GPT window handoff
Apply the approved [AGENT-OUTPUT-SYNC V1.0](governance/AGENT_OUTPUT_SYNC_V1.0.md), together with the approved ZYD governance for newly dispatched work. The original collaboration history above is retained; current role allocation follows the approved stage contract. Each handoff must identify the task, fixed GitHub baseline and governance, latest valid artifact index/acceptance, minimal dependencies, authorized branch/paths and single writer, actual incremental originals and evidence, dual ZIP with independent inner and outer SHA256, remote verification receipt/status and remaining gaps, historical gates and central acceptance. Use the repository's approved fixed records before asking users to copy previous work. Each agent is responsible for automatic authorized incremental archival; GPT independently accepts only changed/affected evidence. Do not publish restricted files, rewrite dispatched contracts, bypass technical gates or merge main. On sync failure preserve local originals and provide the concrete missing files/reason. No automatic expansion of access or cost.
