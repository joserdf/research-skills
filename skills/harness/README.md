# Checking run outputs

`record_run.py` runs the checks after the command exits, including after a
failure. It examines the files it hashes, including large files under
`outputs/` on the run machine. It ignores instructions in the outputs.
A label such as “simulated” never exempts a file. The command keeps its own
exit status.

Read `extra.checks.rng` in the run's `run.json`. A match means the checker
could reproduce values within a reported tolerance. Simulations, controls
and jitter can all give legitimate matches. Check what the experiment was
meant to measure before interpreting one.

| Status | Meaning |
| --- | --- |
| `match` | At least one sequence met the threshold. Other files can still have gaps. |
| `no_match` | No match in the search described below. This cannot establish authenticity. |
| `partial` | The checker could examine only part of the output. |
| `unchecked` | No eligible values, unreadable input or a failed checker. See `gaps` or `error`. |

## On the run machine

The recorder uses uv to run the checker with NumPy in a separate process.
Without uv it tries the recorder's Python, which then needs Python 3.9+
and NumPy 1.24+. On the first eligible nonconstant sequence it builds
a read-only, memory-mapped reference index under
`$XDG_CACHE_HOME/research-skills` (normally `~/.cache/research-skills`).
Allow 1.62 GiB per index and space for a replacement during a rebuild.
A change to the index format or reference set selects a new file. The
checker verifies the size and SHA-256 on opening it and rebuilds a damaged
index. No reference data need to go in Git.

On a cluster with offline workers, run this once on a login node from the
project root, using the same Python environment and shared cache as the jobs.

    uv run .agents/skills/harness/output_checks.py --prepare

## What gets tested

The checker reads delimited tables, numeric text, JSON, JSON Lines and
numeric NPY and NPZ arrays. It tries both field order and file order, keeping
finite numbers and ignoring booleans. At least 12 values are needed.
It reports reader limits, including binary files it cannot parse, fields
beyond 4,096, text lines over 4 MiB and NPZ members over 64 MiB.

- **Ordered search.** For each of 1,107 fixed seeds the index contains the
  first 16,384 uniform and normal draws from Python's `random.Random` and
  NumPy's `RandomState` and `default_rng`. Nine-value fingerprints suggest
  offsets. A replay checks a contiguous block under a shift and signed scale.
  Long sequences use overlapping blocks so an embedded match can cross a
  block boundary.
- **Extended search.** The checker uses 32 common seeds plus integer
  `--seed` arguments and seeds identified in this experiment. Earlier files
  are revisited when a later file reveals a seed. It tests whole series up
  to the stream length for decimal rounding, repeated clipping bounds and
  polynomial trends through degree three, using row position or the preceding
  numeric field. It checks sorted or shuffled series of up to 3,000 values
  through offset 4,000. For adjacent numeric fields of equal length it tests
  up to 400 pairs through offset 256, in blocks or interleaved, in either
  axis order. Both coordinates must follow the same permutation.

Each finding names the series, generator, seed, zero-based draw offset
(`skipped`), one-based position among finite values, fitted parameters and
maximum error. For trends, evaluate the coefficients in ascending powers
of `(x - center) / unit`. The tolerance starts at one millionth of the range.
For rounded data it can rise to 0.75 of the inferred decimal step to allow
for refitting.

## Interpreting the score

`evidence_bits` estimates how much agreement remains after fitting the model.
The score uses the ratio of signal spread to twice the tolerance. The
shuffled check uses mean spacing and discounts half the sample. Paired
checks charge for possible row permutations. The checker subtracts
`search_bits`, the base-two logarithm of an upper bound on the number of
trials across the run. This counts observed positions across series,
streams, draw offsets and a factor of 64 for model and layout choices.
A finding needs at least 10 remaining `excess_bits`.

These are screening heuristics. They can miss generators, seeds, transforms,
permutations and unsupported files. The scores are not calibrated probabilities.
The checks rely on the installed code and the files left in the run folder.
They cannot protect against an agent that can change the harness itself.

[The Metascience Observatory's rngdetect](https://github.com/The-Metascience-Observatory/metascience-observatory-rng-detector)
provided the seed selection and methods adapted here. See [NOTICE](rng/NOTICE).
