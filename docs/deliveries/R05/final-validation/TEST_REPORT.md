# R05 final verification — experimental integration acceptance

Evidence: maintainer-supplied r05-real-20261212-082931.zip, SHA-256 53cd2620a8c9c2eb74e314ae3a26d40347115d660d02a86cd8d8de0b243bbe9e. Windows Python 3.14.6, KiCad 10.0.8. No new test execution during archive review.

- main: ceb43e966ba3b247bdcaa177e01bcfe8fe4fb64a
- PR #2: 7e4b805b30f55fc21c606533cc48a9da7f4e55c8
- PR #3: 81d3ded428fafb4a7140481fb399b4256a0dbf9e
- PR #4: 68b779844380b6982323462ce412a43cdcd7edf2
- PR #5 archive baseline: 9fbc55febf05cc056c3f6d722bddb7ad3714d867
- Integrated tree: ea69b7184b0d521f92c60abe837950c0d3900fd8

CRC passed; 15/15 declared SHA-256 entries matched, 40/40 source blobs matched after CRLF normalization; reconstructed tree matched recorded tree and union of pinned remote branches. Three raw artifact hashes and before/after root input hashes matched. Nine initial project file hashes recorded; dependent files were not rehashed after tool execution.

Full Windows suite: 78/78 passed in 5.473s with PYTHONUTF8 override removed. Merge, source archive, unittest, probe, netlist, cleanup all exit 0. Actual ERC and DRC: KiCad exit 5, wrapper exit 1, status failed, not tool_error; complete severity coverage (error/warning/exclusion), zero excluded findings. ERC 2 errors (unconnected pins) + 1 warning (off-grid endpoint); 4 ignored rules. DRC 1 error (missing connection) + 1 warning (dangling track); 5 ignored rules. XML export: 1 component, 2 unconnected nets, 2 sheet records (root and child). No schematic parity check requested; empty parity array is not proof of parity.

Decision: experimental software integration, Windows compatibility and real CLI negative-path/report/export validation accepted. Clean real ERC/DRC positive path, complete dependency attestation, parity, production release and training admission NOT established. production_ready=false; all_checks_exit_zero=false. Existing USB-C 5V semantic false block remains. Recommend maintainer approval of experimental PRs only, not board approval. No merges or feature changes in this review. Raw logs/netlist and local paths kept out of public GitHub; original ZIP retained in chat delivery.
