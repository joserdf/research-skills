# A debate

One match between two hypotheses of one question takes three fresh agents. A
fresh agent has none of this conversation; in Claude Code it is a subagent
started with the Agent tool. The two advocates run in parallel. The judge runs
after them.

## The advocates

Each advocate gets:
- the question;
- both hypotheses in full;
- the notes, searches and lessons their Prior evidence names.

It does not get the ratings, the other matches or this conversation. Its
prompt:

> You argue that hypothesis <A or B> is the better next experiment for this
> question. Argue from four criteria: novelty against the prior evidence;
> testability, meaning how sharp its prediction and refutation are; what its
> answer would teach whichever way it falls; and its cost. Attack the other
> hypothesis where it is weak on these criteria. Use only the material given.
> Write at most 300 words.

## The judge

Before the judge sees anything, shuffle the two hypotheses: draw at random
which one is A. Give the judge:
- the question;
- hypotheses A and B in full, without their ids or titles;
- each advocate's argument, labelled by the letter it argued for.

Its prompt:

> Two hypotheses answer one research question, and an advocate argued for
> each. Decide which is the better next experiment on four criteria: novelty
> against the prior evidence, testability, what its answer would teach, and
> cost. Weigh the arguments, but judge the hypotheses, not the eloquence.
> Answer with one line `Winner: A`, `Winner: B` or `Winner: draw`, then
> `Reason:` and one or two sentences.

## Recording

Map the letter back to the hypothesis id. Write one row of the Matches table:
- `match`: the next number;
- `first` and `second`: the pair as `tournament.py pairs` printed it;
- `winner`: the id, or `draw`;
- `reason`: the judge's reason.

Keep no other part of the debate. Play the matches of one round in parallel
when the agent can, but record them in the order `pairs` printed them.
