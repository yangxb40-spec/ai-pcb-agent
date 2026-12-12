# Next tasks — R05 closure to R06

1. Obtain explicit maintainer approval for PR #4 (frozen protocol), #2 (experimental KiCad adapter), #3 (Gemini review/requirements/ingest), and #5 (delivery archive). No automatic merge. Preserve the tested source tree; check current heads and conflicts before merge. Do not rerun unchanged R05 tests merely to read existing evidence. If merge changes functional code, validate the changed tree.
2. Start R06 Agent Runtime from the resulting approved main SHA. ChatGPT owns typed task state, tool registry, workflow transitions and evidence persistence. Gemini may independently review runtime contracts or fix the documented USB-C 5V semantic grouping issue in separate owned files, with targeted acceptance tests. No duplicate R03 prompt.
3. Add a known-good, permission-reviewed minimal KiCad fixture for positive-path ERC/DRC and an explicit schematic parity check. Never suppress rules to manufacture a pass. Preserve negative fixture evidence and keep production_ready false until the relevant gates are met.
4. Continue compliant data intake and RAG only with provenance and rights review. No training claim or automatic corpus admission from the fixture.
