"""Build the local reference index. No database, downloads or pickle files.

Seed lists adapted from rngdetect's seeds.py and config.py (see NOTICE).
The packed index and matching code are specific to research-skills.
"""

import hashlib
import itertools
import os
from pathlib import Path
import random
import sys
import tempfile

import numpy as np

DRAWS = 16384
SEEDS = tuple(sorted(set(range(1024)) | set(range(1990, 2031)) | {
    1111, 1234, 1337, 1618, 1701, 2222, 2718, 3141, 3333, 4242, 4321, 4444, 5489, 5555, 6666,
    7777, 7919, 8888, 9999, 10000, 12345, 20000, 27182, 31415, 50000, 54321, 65535, 65536,
    99999, 100000, 123456, 314159, 1000000, 1000003, 1234567, 2000000, 3141592, 8675309,
    13371337, 123456789, 2**31 - 1, 2**32 - 1,
}))
COMMON = (0, 1, 2, 3, 4, 5, 7, 10, 11, 12, 13, 42, 100, 123, 1234, 12345, 2020, 2021,
          2022, 2023, 2024, 2025, 2026, 31415, 666, 777, 999, 1000, 9999, 4242, 5489, 123456789)
NAMES = ("random.Random.random", "random.Random.gauss", "numpy.RandomState.random",
         "numpy.RandomState.standard_normal", "numpy.default_rng.random", "numpy.default_rng.standard_normal")
VERSION = 1
WIDTH = 9
ADDRESS_BITS = 27  # 6 * 1107 * 16384 draws fit in the low bits of a uint64.


def streams(seed):
    uniform = random.Random(seed).random
    gauss = random.Random(seed).gauss
    yield np.fromiter((uniform() for _ in range(DRAWS)), float, DRAWS)
    yield np.fromiter((gauss(0., 1.) for _ in range(DRAWS)), float, DRAWS)
    yield np.random.RandomState(seed).random_sample(DRAWS)
    yield np.random.RandomState(seed).standard_normal(DRAWS)
    yield np.random.default_rng(seed).random(DRAWS)
    yield np.random.default_rng(seed).standard_normal(DRAWS)


def fingerprints(values):
    """Three consecutive triples. Each angle is invariant to shift and signed scale.

    The 36-bit key only proposes alignments. Verify against the original double
    precision values, including draws outside this window, before reporting.
    """
    dx = np.diff(values, axis=-1)
    angle = np.arctan2(dx[..., 1:], dx[..., :-1])
    code = (np.floor(angle * (4096 / np.pi)).astype(np.int64) & 4095).astype(np.uint64)
    return (code[..., :-6] << 24) | (code[..., 3:-3] << 12) | code[..., 6:]


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            checksum.update(block)
    return checksum.hexdigest()


def build(path, seeds):
    """Write, sort in place and atomically publish a complete read-only index."""
    count = len(seeds) * len(NAMES)
    if count * DRAWS > 1 << ADDRESS_BITS:
        raise ValueError("too many streams for the index format")
    print("Building RNG reference index in {} ...".format(path.parent), file=sys.stderr)
    with tempfile.TemporaryDirectory(dir=str(path.parent)) as tmp:
        new = Path(tmp) / path.name
        raw = np.memmap(new, mode='w+', dtype='float64', shape=(count, DRAWS))
        keys = np.memmap(new, mode='r+', dtype='uint64', offset=raw.nbytes,
                         shape=(count, DRAWS - WIDTH + 1))
        offsets = np.arange(keys.shape[1], dtype='uint64')
        for i, row in enumerate(itertools.chain.from_iterable(map(streams, seeds))):
            raw[i] = row
            keys[i] = (fingerprints(row) << ADDRESS_BITS) | (i * DRAWS + offsets)
        keys.reshape(-1).sort()
        raw.flush()
        keys.flush()
        del raw, keys
        checksum = digest(new)
        marker = new.with_suffix('.sha256')
        marker.write_text(checksum)
        os.replace(new, path)
        os.replace(marker, path.with_suffix('.sha256'))
    return checksum


def _verified(path, size):
    marker = path.with_suffix('.sha256')
    if path.is_file() and path.stat().st_size == size and marker.is_file():
        checksum = digest(path)
        if marker.read_bytes() == checksum.encode():
            return checksum
    return None


def cached(seeds=SEEDS):
    """Verify contents before use. Concurrent workers share reads and one build on Unix."""
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "research-skills"
    root.mkdir(parents=True, exist_ok=True)
    spec = (VERSION, DRAWS, WIDTH, ADDRESS_BITS, NAMES, seeds, sys.byteorder)
    identity = hashlib.sha256(repr(spec).encode()).hexdigest()[:16]
    path = root / ("rng-v{}-{}.bin".format(VERSION, identity))
    count = len(NAMES) * len(seeds)
    size = count * (2 * DRAWS - WIDTH + 1) * 8
    with path.with_suffix('.lock').open('a') as lock:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_SH)
        checksum = _verified(path, size)
        if checksum is not None:
            return path, checksum
        if os.name == 'posix':
            fcntl.flock(lock, fcntl.LOCK_UN)
            fcntl.flock(lock, fcntl.LOCK_EX)
            checksum = _verified(path, size)
            if checksum is not None:
                return path, checksum
        return path, build(path, seeds)


class Index:
    def __init__(self, extra=(), seeds=SEEDS):
        path, self.checksum = cached(seeds)
        self.seeds = seeds
        self.raw = np.memmap(path, mode='r', dtype='float64', shape=(len(seeds) * len(NAMES), DRAWS))
        self.keys = np.memmap(path, mode='r', dtype='uint64', offset=self.raw.nbytes)
        self.extra = {}
        self.add_seeds(extra)

    def add_seeds(self, seeds):
        for seed in sorted(set(seeds).difference(self.seeds, self.extra)):
            raw = np.stack(list(streams(seed)))
            ids = np.arange(raw.size, dtype='uint64').reshape(raw.shape)[:, :DRAWS - WIDTH + 1]
            keys = ((fingerprints(raw) << ADDRESS_BITS) | ids).ravel()
            keys.sort()
            self.extra[seed] = (raw, keys)

    def bank(self, seeds):
        for seed in sorted(seeds):
            if seed in self.extra:
                rows = self.extra[seed][0]
            else:
                start = self.seeds.index(seed) * len(NAMES)
                rows = self.raw[start:start + len(NAMES)]
            for name, row in zip(NAMES, rows):
                yield seed, name, row

    def tables(self):
        yield self.raw, self.keys, self.seeds
        for seed, (raw, keys) in self.extra.items():
            yield raw, keys, (seed,)
