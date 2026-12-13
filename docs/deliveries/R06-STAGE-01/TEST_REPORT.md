# R06-STAGE-01 / LED indicator fixture

**Experimental draft. Hold for review.** The project uses a deterministic, fixed-case template and installed KiCad libraries. No model was called. No changes were made to the inherited adapter, opt-in trial, governance, or data gates. No production, training, or manufacturing approval.

## Scope

Parent `0fc19f62906efe3e703de5507aabcc4752a360f5` (PR #6). Main and governance remained pinned to `de929ff8c3355e4c5df68cedbd524dcaa0ad50c9` and `21282389647ae7123fd499156c31518d168bb5f5`. Only three stage modules, their tests, and this summary are part of this delta. The paired design, raw reports, and exports stay in the local engineering archive.

- `python -m pcb_agent.led_template <installed-share/kicad> <new-directory>` generates one 5 V, 330 ohm, red LED trial with two copper layers and local library tables. Only use a trusted KiCad 10 installation. Symbol and footprint extraction depends on this library revision and formatting.
- `python -m pcb_agent.led_readback <directory>` checks the saved fixture. Its wire checks are limited to this drawing. Authoritative connectivity comes from the real exported XML. Call `validate_xml` on the adapter-validated KiCad 10 XML.
- `python -m pcb_agent.led_exports <export-directory>` checks the trial BOM, Gerbers, drill, and preview content. It reads existing local outputs. Generation of fabrication files is separate and requires the verification gates.
- Library data is used in a design under the [KiCad library exception](https://www.kicad.org/libraries/license/). No library collection is included.

## Observed results

Windows, Python 3.14.6, KiCad CLI 10.0.8. Reproduced all five native input files byte for byte using the same installed libraries.

| Check | Actual result |
|---|---|
| Full software suite | `python -m unittest discover -s tests -v` ran once, 98/99 passed, exit 1. All 17 new tests passed. |
| Focused regression | The inherited runner's failing-suite case read a redirected GBK traceback as UTF-8 under a Chinese temporary path. Only that case was retried, with process-local `PYTHONIOENCODING=utf-8`, 1/1 passed, exit 0. The default-encoding failure remains open. |
| Real ERC and DRC with schematic parity | Both exited 0. Complete severity coverage, no findings, exclusions, ignored checks, or missing connections. The project enables additional checks as errors. |
| Physical and XML readback | Three parts, six pads, three named nets, 29 × 16 mm board, 1.6 mm stack. |
| Negative controls | Each DRC exited 5. Wrong resistor value produced a parity mismatch. Shortened return produced a dangling track and an open connection. Reversed LED produced two pin-net conflicts and failed XML topology. |
| Local output readback | Three BOM rows, seven Gerbers plus job, four plated holes, schematic and layout previews, 3D render and STEP assembly with the three footprint models. |

Initial board load, ignored rules, overlapping LED text and X2 job attribute vocabulary were corrected with scoped checks. No earlier result was used as an all-clear. The resistor, LED and connector are experimental choices. Supply tolerance, ambient temperature, optical requirement, final harness and assembly suitability remain unresolved. No SPICE, physical verification, or independent acceptance. The previous USB-C issue remains open. `production_ready=false`.
