# Next task — actual local LED trial

Source SHA: 57c9b6569752909ba7050091872b1c6a99281b0f. Do not repeat R05 or rebuild the generic runtime. First locate the existing local Gordian binary and confirm requirements (Rust >=1.85, Java 25, KiCad 10, configured model). Existing downloaded agent-main may not be the pinned upstream revision; inspect provenance before building or running. Do not reinstall KiCad/Python/Git. No credentials in chat or GitHub. A model provider may charge or transmit the fixed nonsensitive prompt; launch only if the maintainer accepts that configured provider.

PowerShell preflight (no install or model invocation):

```powershell
$root = 'D:\agent-AI设计PCB'
$engine = Join-Path $root 'agent-main\target\release\gordian.exe'
Test-Path -LiteralPath $engine
Get-Command cargo,java,gordian -ErrorAction SilentlyContinue | Select-Object Name,Source
if (Get-Command java -ErrorAction SilentlyContinue) { java -version }
```

If the trusted executable and runtime are available and the configured provider is approved, run from the existing repository, in a detached worktree (adjust engine path if required):

```powershell
$repo = Join-Path $root 'ai-pcb-agent'
$sha = '57c9b6569752909ba7050091872b1c6a99281b0f'
$work = Join-Path $env:TEMP ('pcb-led-src-' + [guid]::NewGuid())
$out = Join-Path $repo ('workspace/r06-led-' + (Get-Date -Format yyyyMMdd-HHmmss))
git -C $repo fetch origin
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
git -C $repo worktree add --detach $work $sha
if ($LASTEXITCODE -ne 0) { throw 'Worktree failed' }
Push-Location $work
try { python -m pcb_agent.led_trial --engine $engine --out $out --allow-model-call; Get-Content (Join-Path $out 'summary.json') -Encoding UTF8 } finally { Pop-Location }
```

Review output directory, actual raw checks and netlist. If no executable, identify local upstream revision/license and prerequisite availability before any build. Use one actual run; do not keep retrying model calls blindly. If the engine cannot run or meet the fixed task, use the approved deterministic template fallback. Once positive ERC/DRC/parity and topology are confirmed, implement/reuse fabrication and preview exports and verify the actual parts. Keep original negative test case and production_ready=false. Share only approved evidence (engine logs may contain sensitive information); no automatic public upload. Gemini can independently review actual generated artifacts rather than reimplement the adapter.
