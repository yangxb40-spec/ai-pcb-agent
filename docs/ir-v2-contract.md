# UH-IR v2 design contract (draft, not implemented)

Review input: Gemini first-round assessment supplied by maintainer; baseline f5483e8.
This PR fixes schema-v1 input boundaries and candidate validation only. v2 must not be accepted until its complete parser, serializer, migration and consumers exist.

## Proposed layers
- RequirementSpec: explicit confirmed constraints, assumptions and open questions; missing values remain unknown.
- CircuitGraph: sheet instances, stable symbol identities, component metadata, pin electrical types, explicit NC and net constraints.
- BoardGraph: footprint instances, pads (including shared pin mappings), board outline, stackup, placement, routes and design rules.
- PartKnowledge: manufacturer/MPN, source revision, verified pin mappings, operating conditions and footprints.

Use source-scoped IDs, sheet instance paths and symbol UUIDs where available; ref and pin are display/join fields, not universally unique identifiers. Multiple units or pads may map to one logical pin. Preserve explicit ambiguity; no guessed connectivity. KiCad exported netlist is the primary logical connection evidence. Do not infer connectivity from a schematic's visual proximity.

Provenance must distinguish parsed facts, verified datasheet facts and model inferences. Store source reference, revision, content SHA-256 and extraction method; inference confidence is not factual verification. Unknown is not false or zero.

Keep v1 Component.pins as tuple[str,...] and existing check_structure API until migration lands. v1 to v2 must preserve missing information as unspecified, never invent electrical types. Define complete JSON schema, versioned round-trip tests, v1 projection and migration before enabling v2.

## Collaboration
ChatGPT owns models.py, data_gate.py and input-contract tests in this PR.
Gemini can independently draft review.py findings, requirements extraction and bounded metadata parsing against existing v1 in a separate branch. Avoid overlapping files; do not merge without maintainer approval. For electrical connectivity, rely on verified KiCad netlist exports. The next shared interface decision must be recorded before any v2 implementation.

## Dataset boundary
Candidate enums and paths are validated, but no artifact-level gate exists. All candidates remain training-ineligible until per-file rights and evidence, exact checks, and human review are implemented. A repository license does not by itself determine training rights. Family grouping reduces leakage; near-duplicate detection and independent split audits are still necessary.
