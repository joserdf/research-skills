# Summary of the rescoring experiment

It is important to note that, in the context of this experiment, the rescoring of the docking poses with the
learned potential was able to achieve a top-1 success rate of 0.74 (95% CI 0.69 to 0.79), which may be
compared with the 0.61 that was obtained by Vina on the very same 285 complexes [@costa2025].
Furthermore, it should be noted that the median RMSD of the top-ranked pose decreased from 2.4 A to 1.6 A,
which suggests, though it does not prove, that the potential penalises clashes more than Vina does.
Moreover, the rescoring took 3.2 GPU hours in total, which is a cost that is likely to be acceptable for
screens of up to roughly 10,000 compounds [@silva2024].
