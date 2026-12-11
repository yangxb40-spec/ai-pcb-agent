# Open hardware data pipeline

## v0.2 scope
Start with verified repository identities and pinned revisions. Candidate listing is not permission to copy, train or redistribute. No external hardware files have been imported and no model weights have been trained.

1. Discover repositories and pin commits. Reject firmware-only projects without suitable design source.
2. Record author, source URL, commit, board revision, per-file SHA-256, hardware license text and scope. Review permissions separately for retrieval, training and redistribution. Quarantine unknown or conflicting terms.
3. Acquire approved inputs into ignored local workspace. Preserve originals; parse in isolation without executing repository scripts. Convert Eagle and legacy KiCad only with a verified converter and record version.
4. Normalize schematic symbols, MPNs, pin mappings, footprints, nets, board stackup, layout geometry and constraints into versioned records. Preserve provenance for every extracted field. Distinguish inferred labels from source facts.
5. Run real KiCad checks and record tool version, command, source hashes, warnings and errors. Require independent engineering review of labels. Keep failed examples as explicitly labeled negatives only after approval.
6. Deduplicate identical and derivative boards. Group all revisions, forks and near-duplicates by board family before assigning train/validation/test. Hold out entire families.
7. First build retrieval-augmented design examples with citations. Next evaluate base models on held-out boards. Only then decide whether supervised fine-tuning or preference tuning of a suitable model is justified. Do not assume hosted ChatGPT or Gemini can be locally weight-trained.

## Dataset gate
The candidate manifest intentionally sets every permission to false until reviewed. A successful JSON check is not legal or engineering approval. Positive training samples require confirmed training rights, actual ERC/DRC evidence and engineering review. Retrieval and redistribution are separately authorized. Use only the minimum necessary data.
Keep raw corpus and model weights outside Git; commit manifests, schema, scripts and aggregate metrics only.

## Acceptance metrics
Track license-approved samples, paired schematic/PCB coverage, parse success, component/pin/net fidelity, family-level split leakage, ERC/DRC outcomes, hallucinated parts and human review. No numeric training claim before measurements.
