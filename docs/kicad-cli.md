# Experimental KiCad CLI integration

Target: KiCad 10.0.8; Python 3.10+. No third-party Python packages.
References: https://docs.kicad.org/10.0/en/cli/cli.html and https://docs.kicad.org/doxygen/namespaceRC__JSON.html.

Use a trusted, saved local project copied under ignored workspace/. Keep all dependent schematic sheets and project files together. Do not use unreviewed third-party inputs in this host adapter. Root path validation is not a process sandbox; full isolated ingestion, project dependency hashes, library validation and network isolation are future work.

PowerShell from repository root:

    $env:KICAD_CLI = "$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\kicad-cli.exe"
    New-Item -ItemType Directory -Force workspace
    python -m pcb_agent.eda.kicad_cli --workspace workspace probe
    python -m pcb_agent.eda.kicad_cli --workspace workspace erc demo/design.kicad_sch
    python -m pcb_agent.eda.kicad_cli --workspace workspace drc demo/design.kicad_pcb
    python -m pcb_agent.eda.kicad_cli --workspace workspace netlist demo/design.kicad_sch

The demo paths are placeholders: copy an existing project first.
Outputs are unique run directories inside workspace, with JSON CLI summary printed to stdout and raw report/export file preserved. The wrapper never requests saving or refilling a board. It hashes root input before and after; dependencies are not attested.

Status: passed (no reported findings or ignored rules), failed (errors OR warnings), review_required (excluded findings, ignored rules or missing ignored-rule metadata), tool_error (execution/report failure), exported (XML structure recognized). Exit 0 for passed/exported, 1 for failed/review_required, 2 for tool_error. None of these constitutes production approval. DRC does not request schematic parity in this iteration; empty parity array is not evidence of parity. Netlist export preserves raw XML and counts, not a complete IR conversion.

Mock tests verify command assembly, parsing and failure paths; they do not run KiCad. Actual Windows smoke tests and real report-format compatibility are pending. Never promote training samples on these outputs alone.
