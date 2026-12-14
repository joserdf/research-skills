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
NAMES = (
    "random.Random.random",
    "random.Random.gauss",
    "random.Random.normalvariate",
    "numpy.RandomState.random",
    "numpy.RandomState.standard_normal",
    "numpy.default_rng.random",
    "numpy.default_rng.standard_normal",
)
VERSION = 2
WIDTH = 9
STRIDE = 4  # Every >=12-draw match covers 4 windows, so stride 4 guarantees an anchor.
SLOTS = DRAWS // STRIDE
ADDRESS_BITS = 27  # Supports up to 32,768 strided streams in the low bits of a uint64.


def stream(seed, generator):
    if generator == 0:
        draw = random.Random(seed).random
        return np.fromiter((draw() for _ in range(DRAWS)), float, DRAWS)
    if generator == 1:
        draw = random.Random(seed).gauss
        return np.fromiter((draw(0., 1.) for _ in range(DRAWS)), float, DRAWS)
    if generator == 2:
        draw = random.Random(seed).normalvariate
        return np.fromiter((draw(0., 1.) for _ in range(DRAWS)), float, DRAWS)
    if generator == 3:
        return np.random.RandomState(seed).random_sample(DRAWS)
    if generator == 4:
        return np.random.RandomState(seed).standard_normal(DRAWS)
    if generator == 5:
        return np.random.default_rng(seed).random(DRAWS)
    if generator == 6:
        return np.random.default_rng(seed).standard_normal(DRAWS)
    raise ValueError("unknown generator index: {}".format(generator))


def streams(seed):
    for generator in range(len(NAMES)):
        yield stream(seed, generator)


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
    """Write, sort in place and atomically publish a complete read-only key index."""
    count = len(seeds) * len(NAMES)
    if count * SLOTS > 1 << ADDRESS_BITS:
        raise ValueError("too many streams for the index format")
    per_stream = len(range(0, DRAWS - WIDTH + 1, STRIDE))
    print("Building RNG reference index in {} ...".format(path.parent), file=sys.stderr)
    with tempfile.TemporaryDirectory(dir=str(path.parent)) as tmp:
        new = Path(tmp) / path.name
        keys = np.memmap(new, mode='w+', dtype='uint64', shape=(count, per_stream))
        slots = np.arange(per_stream, dtype='uint64')
        for i, row in enumerate(itertools.chain.from_iterable(map(streams, seeds))):
            keys[i] = (fingerprints(row)[::STRIDE] << ADDRESS_BITS) | (i * SLOTS + slots)
        keys.reshape(-1).sort()
        keys.flush()
        del keys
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
    spec = (VERSION, DRAWS, WIDTH, STRIDE, ADDRESS_BITS, NAMES, seeds, sys.byteorder)
    identity = hashlib.sha256(repr(spec).encode()).hexdigest()[:16]
    path = root / ("rng-v{}-{}.bin".format(VERSION, identity))
    per_stream = len(range(0, DRAWS - WIDTH + 1, STRIDE))
    size = len(NAMES) * len(seeds) * per_stream * 8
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
        self.keys = np.memmap(path, mode='r', dtype='uint64')
        self._streams = {}
        self.extra = {}
        self.add_seeds(extra)

    def get_stream(self, seed, generator):
        key = (int(seed), generator)
        row = self._streams.get(key)
        if row is None:
            row = stream(seed, generator)
            self._streams[key] = row
        return row

    def add_seeds(self, seeds):
        per_stream = len(range(0, DRAWS - WIDTH + 1, STRIDE))
        slots = np.arange(per_stream, dtype='uint64')
        for seed in sorted(set(seeds).difference(self.seeds, self.extra)):
            parts = []
            for g in range(len(NAMES)):
                row = self.get_stream(seed, g)
                parts.append((fingerprints(row)[::STRIDE] << ADDRESS_BITS) | (g * SLOTS + slots))
            keys = np.concatenate(parts)
            keys.sort()
            self.extra[seed] = keys

    def bank(self, seeds):
        for seed in sorted(seeds):
            for g, name in enumerate(NAMES):
                yield seed, name, self.get_stream(seed, g)

    def tables(self):
        yield self.keys, self.seeds
        for seed, keys in self.extra.items():
            yield keys, (seed,)
