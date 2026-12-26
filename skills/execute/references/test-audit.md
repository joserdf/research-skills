# Test audit

A test audit asks whether a suite is worth its cost: tests that add nothing,
pin wording instead of behaviour, or spend long setup on a small check. It
runs twice in an experiment's life, on different suites:

- **The project's own tests**, at Verification in `execute`, before the phase
  `reporting`. `check_experiment.py` refuses `reporting` without a current
  record in `reviews/test-audits/`.
- **A hidden `tests` validator**, in the planning session, before
  `vault.py add`. `vault.py add` refuses a `tests` bundle without a reviewed
  `TEST_AUDIT.json` inside it. The record is sealed with the bundle and never
  leaves the vault; the executor never sees it.

## Collect the evidence

From the experiment folder, for the project's tests:

```
python3 ../../.agents/skills/harness/testaudit.py collect --root ../.. \
    --tests tests --config pyproject.toml \
    --out reviews/test-audits/<date>.json [--junit <report.xml>] [--budget <seconds>] \
    -- <the project's test command, as words, no shell>
```

For a hidden validator, in its scratch folder before `vault.py add`:
`--root <bundle> --tests <its tests> --out <bundle>/TEST_AUDIT.json`.

- Declare every test path and every runner configuration file. Adding,
  removing or editing any of them makes the audit stale.
- The command runs once, without a shell. A failed command or a timeout is
  recorded, and `collect` exits 1. Without a command, timing is recorded as
  not measured.
- `--junit` reads per-test times from a report that the command wrote. Write
  that report outside the declared test paths.
- When the project has no tests, record why with `--none "<reason>"` instead
  of a command.

The script only measures. It lists test functions with identical bodies, but
it never judges whether a test is redundant.

## The fresh review

Give a fresh agent the record and the suite, never this conversation. For a
hidden validator, it must be an agent of the planning session, never the
executor. It writes a JSON review:

```json
{"reviewer": "<agent>", "summary": "<what it read, what it could not check>",
 "criteria": {"duplicate-case": "...", "wording-pin": "...", "same-path": "...", "slow-setup": "..."},
 "findings": [{"criterion": "same-path", "where": "<file::test>", "evidence": "...",
               "recommendation": "..."}]}
```

The four criteria:

- `duplicate-case`: two tests check the same behaviour, with nothing new in the
  second one;
- `wording-pin`: a test asserts on exact text where behaviour is what matters;
- `same-path`: another input drives the same code path. Keep boundary cases,
  regressions and distinct failure modes; the reviewer gives the evidence that
  the path is really the same;
- `slow-setup`: setup costs far more than the check it serves.

Each criterion gets an assessment, or a stated reason why it could not be
checked. Record the review with
`testaudit.py complete <record> --review <review.json>`.

## Decisions

The audit is mandatory; cutting a test is not. Show the findings to the user
through the question tool, one group at a time. Record each decision in the
finding as `"decision": {"action": "cut|keep|defer", "by": "user", "words":
"<their words>"}`. Findings may stay open.

Make an approved cut in the project's code, then collect a new audit. A
change to a sealed validator is a plan amendment and a resealing
(`vault.py add V<n> --from <folder> --replace`), with a new audit inside the
new bundle.
