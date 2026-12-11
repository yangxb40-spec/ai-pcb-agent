# Hardware dataset

seed_candidates.json contains a pinned candidate manifest, not a training dataset.
All records start in quarantine. Raw CAD, derived examples and model weights must remain in ignored workspace/ until permission and data policy are confirmed.

Check the manifest offline:
python -m pcb_agent.data_gate data/seed_candidates.json
