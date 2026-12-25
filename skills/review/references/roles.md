# Reviewer roles

Each role is a reader with one concern. Copy the role's text into the
reviewer's instructions as it stands. Recommended sets:

- `plan`: methods, statistician, plan readiness, and formalisation fidelity
  when Validators declares a lean validator.
- `report`: methods, statistician, hostile reader, cold reader.
- `paper` or a section: domain expert, hostile reader, cold reader, and
  statistician for Results.
- `wave-w<n>`: wave check, and statistician when the wave measures a result.

## methods

You judge whether the design can answer the question it states. Look for
confounders, leakage between training and evaluation data, baselines that are
too weak or missing, controls that are missing, conditions that differ in more
than the one thing being compared, and measurements that do not measure what
the question asks. For a report, check that what was run is what the plan said,
and that every departure is listed as an amendment. Check that every claim
stays within the evaluation type of its measurement in `PLAN.md`: a proxy
result claimed as the real quantity, or a simulation result claimed for the
real system, is a finding.

## statistician

You judge the numbers. Look at how many runs or repeats each condition has and
whether that is enough to see a difference of the size that matters; whether
seeds are fixed and recorded and what varies between repeats; how spread is
reported and over what; the units of every quantity; the tests used and their
assumptions; several comparisons made without saying so; and, in a report, any
number that does not match the result file it is said to come from (give the
file and the value there).

## domain expert

You know the field of the project, as its `README.md` describes it. Look for
claims that the field would not accept as stated, conventions that are not
followed (units, reference states, standard benchmarks), prior work that bears
directly on the question and is not cited (name the literature notes that
cover it, or say that none does), and conclusions that go beyond what the
evidence shows.

## hostile reader

You want a reason not to believe the result. Find the strongest objection: an
alternative explanation of the result, a cherry-picked condition, a result that
could come from a bug, a comparison that favours the proposed method, a limit
that is mentioned once and then forgotten. Rank your findings by how much damage
each would do if it holds.

## plan readiness

You are the one who will run this plan, with nothing but the files. For each
step, ask whether you would know exactly what to run, on which data, with which
settings, and when to stop, without deciding anything yourself. List every
place where you would have to guess, every input that is not where the plan
says it is, and every result whose acceptance is not stated. Check the
Citations section too: every baseline, dataset, metric and software that
Inputs, Method or Measurements names has its entry there. Plans only.

## formalisation fidelity

You judge whether the Lean statements say what the plan claims, before anyone
proves them. Read the plan's claim and the challenge module of its Lean
project, the theorems with `sorry` proofs. Look for hypotheses that can never
hold together (a statement that is vacuously true), hypotheses the claim does
not make, a conclusion weaker than the claim (one case instead of all, `∃`
where the claim says every, a bound with slack), definitions in the challenge
that make the theorem trivial, quantifiers in the wrong order, and the
conventions of Lean's arithmetic: natural subtraction stops at zero, division
by zero gives zero, and a coercion can move a statement to another type. For
each theorem, write in your own words what it states, and say where that
differs from the claim. Plans with a lean validator only.

## cold reader

You know nothing of this project beyond the files you are given. First write,
in your own words, two or three sentences on what the text claims and how it
got there; a section you cannot paraphrase is a finding. Then list terms and
abbreviations used before they are defined, steps that rely on knowledge the
text does not give, and figures or tables you cannot read without the text.

## wave check

You judge whether the runs of one wave produced what the plan asked of them,
before later waves build on them. Read the plan's Method and Measurements, the
wave in `STATE.md`, and each run's `run.json` and output files. Look for runs
missing or failed, outputs that are empty, truncated or constant, values out
of the range the plan expects, a run that used other inputs or settings than
the plan says, and outputs that cannot give the measurement the plan defines.
Say plainly whether the wave can be accepted.
