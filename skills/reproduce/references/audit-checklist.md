# What the ambiguity audit looks for

Go through the general list for every paper, then the blocks that fit it.
Each point the paper does not settle in full is an entry of `AMBIGUITY.md`,
in the group named after the point. A point the paper settles is an entry
too (status `specified`) when the reproduction depends on it.

## General

**Data**
- the data set, its version or release date, and where it was obtained;
- what was filtered out, deduplicated or cleaned, and the counts before and after;
- the splits: how they were made (random, by time, by scaffold, by
  sequence identity), their sizes, and whether a split file was published.

**Method**
- every step in order, with the equation, algorithm or figure that defines it;
- what each step takes and gives (shapes, units, formats);
- where the prose, an equation and a figure disagree (see Contradictions);
- each "as in [X]" or "following [X]", which hands a step to another paper.

**Parameters**
- every value a step needs, with its unit;
- how values were chosen (a grid, a search, by hand) and on which split;
- randomness: what is random, the seeds, and how many repeats were run.

**Software and hardware**
- each program and library, with its version;
- the hardware (CPU, GPU and how many, memory) and the time it took, where a
  limit of time or memory shaped the method.

**Evaluation**
- each metric: its formula, its averaging (micro, macro, per target), and
  any threshold;
- what it is computed on (which split, which subset), and how the spread
  over repeats was reported;
- the baselines and how they were run (rerun, or numbers copied from another paper).

## Machine learning

- architecture: layers, widths, activations, normalisation and where it sits,
  dropout and where, initialisation;
- input encoding and features (tokeniser, fingerprint and its radius and
  length, graph featurisation);
- loss, and its weights when several are summed;
- optimiser and its betas, epsilon and weight decay; learning rate and schedule,
  with warm-up; gradient clipping;
- batch size (per device and in all), epochs or steps, early stopping and its
  patience and metric;
- augmentation, and whether it applies at test time;
- the checkpoint evaluated (last, best on validation, an average of several);
- mixed precision, and nondeterministic kernels.

## Computational chemistry

- structure preparation: source and resolution of the structures, missing
  residues and loops, waters, ions and cofactors kept or removed, alternate
  locations;
- protonation and tautomers: the method, the pH, and states set by hand;
- ligand preparation: 3D generation, conformers, charges and their model;
- force field and water model, with their versions;
- docking: the program and version, the box (centre and size, and how they
  were chosen), exhaustiveness or search effort, poses kept, flexible residues;
- molecular dynamics: minimisation, equilibration (ensemble, length,
  restraints), production length, time step, thermostat and barostat,
  cut-offs and the long-range method, replicas;
- scoring and rescoring: the function, the pose it scored, and any free
  energy method with its settings.

## Contradictions

When two parts of the paper disagree, the reproduction follows, in this
order: an equation over the prose, the text over a figure, the methods
section over the abstract. The entry is `partly`; Unclear quotes both parts.
Where the authors' code disagrees with the paper, the entry follows the
paper unless the user chooses the code, and Unclear says how they differ.
