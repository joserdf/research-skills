# /// script
# requires-python = ">=3.9"
# dependencies = ["numpy>=1.24,<3"]
# ///
"""Reproducible negative controls. Run with uv run benchmarks/rng_controls.py."""

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/harness"))
from rng import match
from rng.index import COMMON, Index
from output_checks import Search


def controls(count, advanced):
    index = Index()
    bank = list(index.bank(COMMON))
    # Independent bit generator and non-indexed seed. Each column is scored
    # as a separate run so the benchmark size cannot raise the threshold.
    random = np.random.Generator(np.random.Philox(7306721))
    rates = {}
    before = monotonic()
    for i in range(max(count, advanced)):
        n = [12, 15, 30, 64, 100][i % 5]
        x = random.random(n)
        z = random.standard_normal(n)
        sample = (z, np.round(z, 2), np.clip(z, -.8, .8), np.sort(x),
                  z + .05 * np.arange(n), np.cumsum(z), np.exp(z), x)[i % 8]
        search = Search([])
        search.positions = n

        def check(method, hit):
            stats = rates.setdefault(method, dict(tested=0, matches=0))
            stats['tested'] += 1
            if hit and match.score(hit, search.trials):
                stats['matches'] += 1

        if i < count:
            check("ordered", next(match.ordered(sample, index), None))
        if i < advanced:
            check("trend_or_rounded", match.trend(sample, bank))
            check("shuffled", match.shuffled(sample, bank))
            check("paired", match.paired(random.random(n), sample, bank))
    return dict(reference=index.checksum, seconds=round(monotonic() - before, 2), results=rates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ordered', type=int, default=100000)
    parser.add_argument('--advanced', type=int, default=512)
    args = parser.parse_args()
    print(json.dumps(controls(args.ordered, args.advanced), indent=2))
