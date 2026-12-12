# Remaining tasks

1. Reuse R04 runner on Windows with pinned main `ceb43e966ba3b247bdcaa177e01bcfe8fe4fb64a`, PR #2 `c1ad63ebced529f602acb93c4f38bdfc5d0c0243`, PR #3 `81d3ded428fafb4a7140481fb399b4256a0dbf9e`. Run entire suite plus trusted saved local KiCad project ERC, DRC, and netlist export. If project not available, run unit-only and label real checks not run. Do not use old default Gemini SHA. Keep reports private if design is proprietary.
2. Confirm USB-C 5V semantic grouping without weakening genuine USB + 12V conflict detection. Reproduction in remaining_risk.txt; conservative false block, not fixed. Complex negation scope still limited; no unchecked schematic generation. Multi-unit/hierarchy and dependency attestation remain deferred.
3. PR #4 docs-only merge and PR #2/#3 merges require maintainer approval after applicable evidence. Do not merge main automatically.
4. After integrated validation, proceed Agent Runtime and compliant hardware-data pipeline; no duplicate R03 prompt.

PowerShell from repository directory (replace trusted local project paths; no reinstall):

```powershell
git fetch origin
$runner = Join-Path $env:TEMP 'ai-pcb-verify-integration.py'
git show c1ad63ebced529f602acb93c4f38bdfc5d0c0243:scripts/verify_integration.py | Set-Content -Encoding UTF8 $runner
if ($LASTEXITCODE -ne 0) { throw 'Cannot retrieve pinned runner' }
$evidence = Join-Path (Get-Location) ('workspace/r05-evidence-' + (Get-Date -Format yyyyMMdd-HHmmss))
python $runner --repo . --base ceb43e966ba3b247bdcaa177e01bcfe8fe4fb64a --chatgpt c1ad63ebced529f602acb93c4f38bdfc5d0c0243 --gemini 81d3ded428fafb4a7140481fb399b4256a0dbf9e --out $evidence --project-dir 'D:\path\to\trusted-project' --schematic 'design.kicad_sch' --pcb 'design.kicad_pcb'
```
If only unit tests are possible, replace the project-dir/schematic/pcb arguments with `--unit-only`. Inspect summary.json and actual logs; zero exit is not production approval. Output outside the design project.
