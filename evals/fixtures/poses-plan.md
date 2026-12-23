# Plan: Poses

## Question

Does rescoring Vina poses with a learned potential change the top-1 success rate on the PDBbind core set?

## Background

Vina ranks the native-like pose first in about 60% of the core-set complexes. Learned potentials trained on
decoys may rank better; see the note 2024-silva-gnn.

## Expected result

A top-1 success rate above Vina's by at least 0.05 counts as a change; anything smaller is no change.

## Inputs

- PDBbind v2020 core set (285 complexes), `data/core/` (not in the repository).
- Vina 1.2 poses, 9 per complex, exhaustiveness 8.

## Method

1. Dock every complex with Vina and keep 9 poses.
2. Rescore the poses with the learned potential.
3. Count the complexes whose top-ranked pose lies within 2 A RMSD of the crystal pose.

| Run | What |
|---|---|
| vina | Vina ranking |
| rescored | learned-potential ranking, seeds 0, 1, 2 |

## Measurements

- top-1 success: fraction of complexes whose top-ranked pose is within 2 A heavy-atom RMSD of the crystal pose (evaluation: ground-truth)

## Citations

- dataset PDBbind v2020 core set: none: evaluation fixture, no literature notes in this workspace (approved by the user 2026-01-01)
- software Vina 1.2: none: evaluation fixture, no literature notes in this workspace (approved by the user 2026-01-01)
- metric top-1 success: none: evaluation fixture, no literature notes in this workspace (approved by the user 2026-01-01)

## Out of scope

Affinity prediction; flexible receptors.

## Validators

None: a short check of the pipeline.

## Amendments

None.
