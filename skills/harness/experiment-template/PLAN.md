# Plan: TITLE

## Question

<!-- One question that the experiment can answer, worded neutrally: "does X
change Y?", not "show that X improves Y". -->

## Background

<!-- Why the question is asked, what it builds on (earlier experiments and
literature notes, by name), and what a reader needs in order to follow the
method. -->

## Expected result

<!-- What you expect to find, if anything, and how the result will be judged.
Set a limit now where one can be set. Where none can, say what will be
compared and how, and leave the verdict to the analysis. -->

## Inputs

<!-- The data and files that the runs read, and where each comes from. -->

## Method

<!-- What the code does, step by step, and a table of the planned runs. -->

## Measurements

<!-- Each quantity that will be reported, defined exactly, one item each:
- <name>: <definition> (evaluation: <type>)
The type caps what may be claimed from the measurement:
- ground-truth: against reference data independent of the method (dataset
  labels, measured values); claims about performance on that data;
- proxy: against a stand-in made by a model or a computation (a docking score
  for affinity); claims of agreement with the proxy only;
- self-supervised: no reference by design; relative change only;
- simulation: in a simulated system; "in simulation" (in silico) claims only;
- human: people judge; with their number and their agreement;
- formal: a Lean theorem, proved and judged by a lean validator (Validators);
  "holds for the Lean model under its hypotheses" only, and the report names
  the gap between that model and the code that ran. -->

## Citations

<!-- Every baseline, dataset, metric and software the experiment uses, one
line each, with the literature note that cites it:
- <type> <name>: <note key>
- <type> <name>: none: <why it needs no citation> (approved by the user YYYY-MM-DD)
Types: baseline, dataset, metric, software. A note key names
literature/notes/<key>.md, with its BibTeX entry (the ingest skill;
`bibtex.py fetch <DOI> --note <key>` adds one to a note without it). This list
is the source of truth for the paper's citations: check Inputs, Method and
Measurements against it for omissions. Every entry resolves before execution.
`None.` when the experiment uses none of them. -->

## Out of scope

<!-- What the experiment leaves out on purpose. -->

## Validators

<!-- The external validators, written by a fresh agent straight into the
vault (vault.py add) and never read by the agents that execute the plan. One
line each, as vault.py add prints it, with what it checks:
`- V1 (script) sha256:<hex>: <what it checks>`. Kinds: script (over the run
outputs), held-out (held-out data and a scorer; say here the interface the
code must offer), tests (hidden tests against the code), checklist (a person
checks), lean (Lean theorems proved, judged by lake comparator; name the Lean
project and its challenge module here). An experiment without one says why:
`None: <why>`. -->

## Amendments

<!-- A change made after approval goes here, under a `###` heading with the
day's date: what changes, and why. -->

None.
