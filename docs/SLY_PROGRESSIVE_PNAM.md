# SLY Progressive PNAM

## P0 — Native Capture Tracker
- Append a sidebar page to WizardWindow (index 9; preserve existing indices 0–8).
- Use Workspace/project and CaptureManager as authoritative sources; no second capture library.
- Show captured, validated, pending, failed, synthetic and missing combinations separately, checking WAV presence and native QA.
- Provide per-axis coverage and pairwise matrices filtered by all other controls. Avoid exhaustive Cartesian materialization for large grids.
- Persist session cursor and capture plan per project atomically; resume by full parameter vector and split, not row index. Reconcile on reopen.
- Reuse Extend Parameter Grid and missing-combination workflows. Preserve legacy projects and original WAVs.

## P1 — Progressive expansion
- Allow arbitrary permitted values (0.5, 1, custom); preserve prior recordings.
- Add dimensions with explicit historical fixed values; never silently assume unknown metadata. Preserve calibration, train/validation partitions and capture provenance.
- Version new models independently; evaluate warm-start compatibility and held-out cross-axis combinations.

## Research
- Uncertainty-driven physical capture planning and interaction modeling.
- Export a single multidimensional PNAM only after runtime dimension and format compatibility are verified.
- Never label predictions as physically captured data.

## Acceptance criteria
- Restart/resume after interruption; missing audio detected; duplicate captures distinguished.
- Grid expansion preserves old WAVs; legacy projects load; bounded planning avoids combinatorial explosion.
- Native navigation regression tests and full existing suite green before merge.
- Stable branch unchanged.
