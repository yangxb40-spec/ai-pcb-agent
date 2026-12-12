# R03: KiCad check coverage regression and integration validation

## Scope
Base PR #2: 8723cb0507ef66dd17eb7d871cd248b65136c673.
Gemini PR #3 snapshot: 0298fd139497bc0f2741ff337a9c6968fe1dfbef.
Existing PRs were reused; no new implementation of the parser or adapter.

## Verified defect and repair
An ERC report with included_severities=["error"] and zero findings was classified as passed before the patch. Reproduced with the existing mock runner. KiCad's DRC JSON schema describes error, warning, and exclusion in included_severities; both ERC and DRC report structs carry that field. References: https://schemas.kicad.org/drc.v1.json and https://docs.kicad.org/doxygen/rc__json__schema_8h_source.html .

The adapter now records included_severities and severity_coverage. A missing or partial coverage declaration cannot produce passed. Malformed values are tool_error. Actual error or warning findings still result in failed even when coverage is partial. No change to production_ready=False. A complete severity declaration does not establish full project validity or schematic parity.

## Evidence
- Reconstructed local test inputs from exact GitHub blobs and the Gemini ZIP. SHA checks were performed for the copied Python files; the environment cannot resolve github.com for a full checkout.
- Before patch: 17 adapter mock tests + 15 Gemini tests = 32/32 passed.
- After patch: 22 adapter mock tests + 15 Gemini tests = 37/37 passed, 0.029s.
- Five additional regression tests. Full 27-test main baseline not rerun in this partial snapshot.
- Actual KiCad CLI, ERC/DRC and XML netlist export not run; KiCad is not installed in the execution environment. No dataset admission or training.

## Prompt review
Preflight: 2/2/2/2/2/2 = 12/12 (task design).
Retrospective: 2/2/2/1/2/2 = 11/12 (qualitative). Network restriction required reconstruction and blob verification, not an invented full-checkout result. No repeated feature implementation or new duplicate PR. Reuse the same test evidence and ZIP in the next round; prioritize one local full-suite run and actual KiCad smoke test. Existing PR #3 source remains unchanged. Main and PR #4 remain unmerged pending maintainer authorization.
