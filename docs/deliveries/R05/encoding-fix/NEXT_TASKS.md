# Next tasks

Use the existing runner from new PR #2 SHA and reviewed PR #3 SHA. With a trusted saved KiCad project, execute the entire integrated suite plus real probe, ERC, DRC, XML netlist export in one run; remove PYTHONUTF8 override to verify the Windows fix under the original environment. Expect 78 tests if no other changes; actual result not yet known. Preserve summary.json, test_output.txt, probe.log, erc.log, drc.log, netlist.log and raw reports. Do not claim pass for missing checks or approve production.

PowerShell, from repository root, with project path and filenames replaced by the actual trusted project:

```powershell
git fetch origin
if ($LASTEXITCODE -ne 0) { throw 'Git fetch failed' }
$runner = Join-Path $env:TEMP 'ai-pcb-verify-integration.py'
$code = git show 7e4b805b30f55fc21c606533cc48a9da7f4e55c8:scripts/verify_integration.py
if ($LASTEXITCODE -ne 0) { throw 'Runner retrieval failed' }
$code | Set-Content -Encoding UTF8 $runner
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$evidence = Join-Path (Get-Location) ('workspace/r05-real-' + (Get-Date -Format yyyyMMdd-HHmmss))
python $runner --repo . --base ceb43e966ba3b247bdcaa177e01bcfe8fe4fb64a --chatgpt 7e4b805b30f55fc21c606533cc48a9da7f4e55c8 --gemini 81d3ded428fafb4a7140481fb399b4256a0dbf9e --out $evidence --project-dir 'D:\path\to\trusted-project' --schematic 'design.kicad_sch' --pcb 'design.kicad_pcb'
Get-Content "$evidence\summary.json"
Get-Content "$evidence\test_output.txt" -Tail 12
```

Remaining: USB-C 5V semantic false block; full KiCad dependency/provenance limitations. PR merges require maintainer approval. No new Gemini task before validation.
