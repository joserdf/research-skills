# Seeded-error benchmark

This offline regression benchmark checks whether the deterministic research
checks reject known errors for the intended reason. It does not evaluate an
agent or a model's research judgment, and it is not an estimate of error
prevalence or general detection accuracy.

## Run

From the repository root, with git and Python 3.6 or later:

```sh
python3 -I -B tests/seeded_errors/benchmark.py
python3 -I -B tests/seeded_errors/benchmark.py --gate experiment
```

The runner exits 0 only if every selected case matches its expectations; 1
means a mismatch or fixture/setup failure; argparse uses 2 for invalid options.
`--gate` accepts `experiment`, `claims`, `paper`, `latex`, `citations`,
`vault-guard` or `vault-run`.

The normal unittest suite includes every case plus tests of the benchmark
oracle (the full suite requires Python 3.9 or later):

```sh
python3 -B -m unittest discover -s tests -p test_seeded_errors.py -v
```

No model calls, credentials, network, external Python packages or TeX
compilation are needed. LaTeX cases use synthetic log files. All projects,
vaults, worktrees and git history live under fresh temporary directories and
are removed afterward. Child processes get a temporary HOME, isolated Python
(`-I -B`) and a restricted environment; git ignores global/system configuration
and uses no hooks or templates. This is test isolation, not a security sandbox.

## Protocol

Each gate has a clean fixture that must pass. Every seeded case builds that
same fixture afresh, changes one condition, and calls the real CLI. Fixtures
use the actual experiment templates and setup helpers, rather than mocking
the checks. A fixture setup failure fails the case; it cannot count as a
successful detection.

For a seeded error the oracle requires both the expected exit status and the
named diagnostic. It checks the exact number and order of hard diagnostics
and notices, using explicit case-sensitive substrings for their text. Extra
hard failures, missing notices and unrecognized output fail the case. Expected
exit codes are 1 for the five check families and 2 for vault refusals. Warning
controls must exit 0 and print their expected notices. Other controls must
pass without notices.

Citation refusal must not create a bibliography; success must write the
expected entry. Vault refusal must neither write validator results nor
register an executor. Successful guard calls must register their synthetic
executor; successful runs must write a passing result with the validator's
fixture output.

## Coverage

There are 60 cases: 7 clean fixtures, 35 seeded errors, 11 warning-only
controls and 7 other passing controls.

| CLI family | Seeded errors | Passing controls beyond the clean fixture |
|---|---|---|
| Experiment | Missing measurement type or plan review; changed recorded input or output; unaccepted wave; stale run table | Stall warning |
| Claims | Missing claims file; changed source note; unsupported or wrong-source verdict | Partial verdict; uncertain source notice; uncited number and finding cue (Portuguese); own result and plain prose with no uncited notice |
| Paper | Unreported number; open source experiment; steps completed out of order; inline TikZ | Comment-only number ignored |
| LaTeX | Undefined reference or citation; pending rerun; missing glyph; Biber error | Overfull box; substituted font shape |
| Citations | Missing note; mismatched BibTeX key; missing identifier or BibTeX block | Eprint identifier; comment-only citation ignored |
| Vault guard, separately repeated for run | Missing main/worktree Claude vault deny; missing main opencode vault deny; later narrow worktree allow; missing main Claude hidden-paper deny; missing worktree opencode hidden-paper deny | Shared/local bypass-mode warning; later effective deny restores protection |

The benchmark is a selected regression set, not exhaustive coverage. In
particular, it does not validate prose entailment, real paper correctness,
TeX compilation/rendering, remote data or runtime agent permissions. Claims
verdicts and evidence are explicitly synthetic fixture data. Permission tests
check local configuration validation only: they do not prove a host enforces
denies or restrict shell access. Warning on `bypassPermissions` is intentional;
its runtime denial behavior remains unverified.

## Extend

Add a uniquely named `case(...)` to `benchmark.py`, using one gate's existing
builder where possible. For a new gate, add a clean fixture and at least one
seeded error and passing control. Keep each seed independent, avoid unrelated
invalid setup, and name a diagnostic specific enough to distinguish the
intended fault. The unittest wrapper automatically registers all cases.
Oracle tests separately verify that wrong exit codes, unrelated/extra
failures, missing notices, and blocked controls cannot pass.

## Inspiration

The clean-study / one-known-error / named-check protocol follows the idea
recorded for Felipsgami/Rigorous-Research in the repository's
[upstream-and-peers research brief](../../docs/research/2026-12-19-upstream-peers.md).
This implementation and all fixtures are original; no upstream code or test
data is copied or vendored.
