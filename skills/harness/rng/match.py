"""Propose alignments, then replay them. Scores are screening heuristics.

Adapted from rngdetect's affine, ordered, evidence, scoring and trend methods
(see NOTICE). Use a common verifier and account for the entire run at the end.
"""

import math

import numpy as np

from .index import ADDRESS_BITS, DRAWS, NAMES, SLOTS, STRIDE, WIDTH, fingerprints

MINIMUM = 12
MARGIN = 10
RELATIVE = 1e-6


def tolerance(y):
    """Infer a decimal grid or float32 quantization only if *all* values lie on it."""
    floor = RELATIVE * float(np.ptp(y))
    for places in range(10):
        step = 10. ** -places
        if step <= floor:
            break
        units = y / step
        if np.max(np.abs(units - np.rint(units))) < 1e-6:
            return max(floor, .75 * step)
    with np.errstate(over="ignore"):
        f32 = y.astype(np.float32)
    if np.isfinite(f32).all() and np.array_equal(y, f32.astype(np.float64)):
        return max(floor, .75 * float(np.spacing(np.float32(np.abs(f32).max()))))
    return floor


def bits(count, spread, limit, parameters=2):
    """Approximate information beyond the fitted parameters, in bits."""
    if count <= parameters or spread <= 2 * limit or not limit > 0:
        return 0.
    return (count - parameters) * math.log2(spread / (2 * limit))


def score(hit, trials):
    """Charge each finding for all searched positions, streams and model choices."""
    cost = math.log2(max(1, trials))
    excess = hit["evidence_bits"] - cost
    hit.update(search_bits=cost, excess_bits=excess)
    return math.isfinite(excess) and excess >= MARGIN


def finding(kind, seed, name, offset, n, error, limit, evidence, **details):
    return dict(status="match", kind=kind, generator=name, seed=int(seed), skipped=int(offset),
                first_value=1, count=int(n), max_error=float(error), tolerance=float(limit),
                evidence_bits=float(evidence), **details)


def alignments(y, keys, seeds, index):
    """Bin collisions are harmless. The caller must verify every proposed match."""
    needles = fingerprints(y) << ADDRESS_BITS
    starts = np.searchsorted(keys, needles)
    ends = np.searchsorted(keys, needles + (1 << ADDRESS_BITS))
    for pos in np.flatnonzero(ends > starts):
        for word in keys[starts[pos]:ends[pos]]:
            row, slot = divmod(int(word) & ((1 << ADDRESS_BITS) - 1), SLOTS)
            seed_idx, generator = divmod(row, len(NAMES))
            seed = seeds[seed_idx]
            yield int(pos), seed, NAMES[generator], index.get_stream(seed, generator), slot * STRIDE


def ordered(y, index):
    """Grow a matching nine-point anchor in both directions, then refit."""
    covered = 0
    for keys, seeds in index.tables():
        for pos, seed, name, stream, skip in alignments(y, keys, seeds, index):
            if pos < covered:
                continue
            x = stream[skip:skip + WIDTH]
            a = y[pos:pos + WIDTH]
            spread = float(np.ptp(a))
            if not spread:
                continue
            dx = x - x.mean()
            scale = (dx @ (a - a.mean())) / (dx @ dx)
            shift = a.mean() - scale * x.mean()
            if np.max(np.abs(a - (shift + scale * x))) > spread * RELATIVE:
                continue
            start, end = pos, pos + WIDTH
            delta = skip - pos
            while start > 0 and start + delta > 0 and abs(
                    y[start-1] - (shift + scale * stream[start-1+delta])) <= RELATIVE * spread:
                start -= 1
            while end < len(y) and end + delta < DRAWS and abs(
                    y[end] - (shift + scale * stream[end+delta])) <= RELATIVE * spread:
                end += 1
            n = end - start
            if n < MINIMUM:
                continue
            a, x = y[start:end], stream[start+delta:end+delta]
            dx = x - x.mean()
            scale = (dx @ (a - a.mean())) / (dx @ dx)
            shift = a.mean() - scale * x.mean()
            error = np.max(np.abs(a - (shift + scale * x)))
            limit = float(np.ptp(a)) * RELATIVE
            if error <= limit:
                hit = finding("ordered", seed, name, start+delta, n, error, limit,
                              bits(n, float(a.std()), limit), shift=float(shift), scale=float(scale))
                hit["first_value"] = start + 1
                yield hit
                covered = end
        covered = 0


def bounds(y):
    """Only repeated endpoints can be treated as clipping. Never discard interior outliers."""
    lo, hi = y.min(), y.max()
    return (lo if (y == lo).sum() > 1 else -np.inf, hi if (y == hi).sum() > 1 else np.inf)


def regression(y, basis, w, keep, clip, limit, minimum=MARGIN):
    """Use the lowest degree that fits and check every value after clipping."""
    for degree in range(basis.shape[1]):
        design = np.column_stack((basis[:, :degree+1], w))
        coeff, _, rank, _ = np.linalg.lstsq(design[keep], y[keep], rcond=None)
        if rank != len(coeff):
            continue
        predicted = np.clip(design @ coeff, *clip)
        error = np.max(np.abs(predicted - y))
        if error <= limit:
            residual = y[keep] - design[keep, :-1] @ coeff[:-1]
            strength = bits(int(keep.sum()), float(residual.std()), limit, len(coeff))
            if strength >= minimum:
                return degree, coeff, error, strength


def candidates(y, basis, keep, stream):
    """Sliding partial correlation after projecting out the polynomial basis."""
    n = len(y)
    # Limit the filter to 48 rows. Verification still covers the whole series.
    stop = min(n, max(48, int(np.flatnonzero(keep)[MINIMUM - 1]) + 1))
    mask = keep[:stop]
    q, _ = np.linalg.qr(basis[:stop][mask])
    residual = y[:stop][mask] - q @ (q.T @ y[:stop][mask])
    length = np.linalg.norm(residual)
    if length <= 1e-10 * np.ptp(y):
        return
    kernels = np.zeros((stop, q.shape[1] + 1))
    kernels[mask] = np.column_stack((q, residual / length))
    all_kept = bool(mask.all())
    mask_weights = mask.astype(float)
    # Each correlation covers all offsets of one stream.
    for seed, name, row in stream:
        draws = np.asarray(row[:DRAWS - n + stop])
        power = moving_sum(draws * draws, stop) if all_kept else np.correlate(draws * draws, mask_weights)
        for kernel in kernels.T[:-1]:
            power -= np.correlate(draws, kernel) ** 2
        dot = np.correlate(draws, kernels[:, -1])
        for offset in np.flatnonzero(dot * dot >= .98 ** 2 * power):
            yield seed, name, int(offset), row[offset:offset + n]


def trend(y, bank, x=None, label="index"):
    """Also covers degree zero, including coarse rounding and clipped values."""
    if not bank:
        return
    x = np.arange(len(y), dtype=float) if x is None else x
    if np.ptp(x) == 0:
        return
    center, unit = float(x.mean()), float(x.std())
    basis = np.vander((x - center) / unit, 4, increasing=True)
    limit = tolerance(y)
    lo, hi = bounds(y)
    minimum = MARGIN + math.log2(len(bank) * DRAWS)
    best = None
    for clip in [(-np.inf, np.inf)] + ([(lo, hi)] if np.isfinite([lo, hi]).any() else []):
        keep = (y > clip[0]) & (y < clip[1])
        if keep.sum() < MINIMUM or y[keep].std() <= 2 * limit:
            continue
        for seed, name, skip, w in candidates(y, basis, keep, bank):
            fit = regression(y, basis, w, keep, clip, limit, minimum)
            if fit is None:
                continue
            degree, coeff, error, strength = fit
            if best is not None and strength <= best["evidence_bits"]:
                continue
            kind = "trend" if degree else "clipped" if not keep.all() else "rounded"
            hit = finding(kind, seed, name, skip, len(y), error, limit, strength,
                          shift=float(coeff[0]), scale=float(coeff[-1]), clipped=int((~keep).sum()))
            if degree:
                hit.update(degree=degree, coefficients=coeff[:-1].tolist(), covariate=label,
                           center=center, unit=unit)
            if not keep.all():
                hit["bounds"] = [float(b) if np.isfinite(b) else None for b in clip]
            best = hit
    return best


def moving_sum(values, n):
    total = np.cumsum(np.r_[0., values])
    return total[n:] - total[:-n]


def shuffled(y, bank):
    """Reject sliding windows by skew and kurtosis before sorting any draws."""
    if not bank:
        return
    n = len(y)
    limit = tolerance(y)
    strength = bits(n / 2, float(np.ptp(y)) / (n - 1), limit)
    # Even the smallest possible search costs one trial per stream offset.
    if strength < MARGIN + math.log2(len(bank) * DRAWS):
        return
    target = np.sort(y)
    center, sd = target.mean(), target.std()
    z = (target - center) / sd
    skew, kurt = np.mean(z ** 3), np.mean(z ** 4)
    fuzz = max(1e-5, limit / sd)
    for seed, name, stream in bank:
        x = np.asarray(stream[:4000 + n])
        mean = moving_sum(x, n) / n
        x2 = x * x
        var = moving_sum(x2, n) / n - mean ** 2
        third = moving_sum(x2 * x, n) / n - mean * (3 * var + mean ** 2)
        keep = np.abs(np.abs(third / var ** 1.5) - abs(skew)) <= 8 * fuzz
        if not keep.any():
            continue
        fourth = moving_sum(x2 * x2, n) / n - mean * (4 * third + mean * (6 * var + mean ** 2))
        keep &= np.abs(fourth / var ** 2 - kurt) <= 32 * fuzz
        for skip in np.flatnonzero(keep):
            w = np.sort(x[skip:skip + n])
            for draws in (w, w[::-1]):
                scale = sd / np.sqrt(var[skip])
                if draws[0] > draws[-1]:
                    scale = -scale
                shift = center - scale * mean[skip]
                error = np.max(np.abs(target - (shift + scale * draws)))
                if error <= limit:
                    return finding("shuffled", seed, name, skip, n, error, limit, strength,
                                   shift=float(shift), scale=float(scale))


def match_pairs(within):
    """Find a one-to-one assignment within tolerance, or None."""
    n = len(within)
    if not (within.any(axis=1).all() and within.any(axis=0).all()):
        return None
    neighbors = [np.flatnonzero(row).tolist() for row in within]
    match_obs = [-1] * n
    match_fit = [-1] * n
    for u in sorted(range(n), key=lambda i: len(neighbors[i])):
        for v in neighbors[u]:
            if match_obs[v] == -1:
                match_obs[v] = u
                match_fit[u] = v
                break
    for start in range(n):
        if match_fit[start] != -1:
            continue
        parent = {}
        queue = [start]
        found = -1
        for u in queue:
            for v in neighbors[u]:
                if v in parent:
                    continue
                parent[v] = u
                nxt = match_obs[v]
                if nxt == -1:
                    found = v
                    break
                queue.append(nxt)
            if found != -1:
                break
        if found == -1:
            return None
        v = found
        while v != -1:
            u = parent[v]
            prev_v = match_fit[u]
            match_obs[v] = u
            match_fit[u] = v
            v = prev_v
    return np.array(match_fit, dtype=int)


def paired(x, y, bank):
    """Check two consecutive blocks and interleaved pairs under one row permutation.

    Correlation is permutation invariant. After screening, require a one-to-one
    assignment in both coordinates, including the association between axes.
    """
    if not bank:
        return
    n = len(y)
    obs = np.column_stack((x, y))
    sd = obs.std(axis=0)
    tol = np.array([tolerance(x), tolerance(y)])
    if np.any(sd <= 2 * tol):
        return
    strength = sum(bits(n, s, t) for s, t in zip(sd, tol)) - math.lgamma(n + 1) / math.log(2)
    if strength < MARGIN:
        return
    center = obs.mean(axis=0)
    rho = np.mean(np.prod((obs - center) / sd, axis=1))
    target = np.sort(obs, axis=0)
    precise = int(np.argmin(tol / sd))
    marginal = (target[:, precise] - center[precise]) / sd[precise]
    for seed, name, stream in bank:
        windows = np.lib.stride_tricks.sliding_window_view(np.asarray(stream[:256 + 2*n]), 2*n)
        for layout, a, b in (("xy", windows[:, :n], windows[:, n:]),
                             ("zip", windows[:, ::2], windows[:, 1::2])):
            u = a - a.mean(axis=1, keepdims=True)
            v = b - b.mean(axis=1, keepdims=True)
            corr = np.sum(u*v, axis=1) / np.sqrt(np.sum(u*u, axis=1)*np.sum(v*v, axis=1))
            possible = np.flatnonzero(np.abs(np.abs(corr) - abs(rho)) <= 3 * np.sum(tol / sd))
            if not len(possible):
                continue
            swapped = "yx" if layout == "xy" else "zip_yx"
            for order, cols in ((layout, (a, b)), (swapped, (b, a))):
                # Vectorise rejection on the more precise axis. This matters for
                # integer row numbers paired with a continuous measurement.
                values = cols[precise][possible]
                z = np.sort(values, axis=1) - values.mean(axis=1, keepdims=True)
                z /= values.std(axis=1, keepdims=True)
                distance = np.minimum(np.max(np.abs(z - marginal), axis=1),
                                      np.max(np.abs(z + marginal[::-1]), axis=1))
                for skip in possible[distance <= tol[precise] / sd[precise]]:
                    draws = np.column_stack((cols[0][skip], cols[1][skip]))
                    scales = sd / draws.std(axis=0)
                    means = draws.mean(axis=0)
                    for signs in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                        scale = scales * signs
                        shift = center - scale * means
                        fitted = shift + scale * draws
                        if np.any(np.abs(np.sort(fitted, axis=0) - target) > tol):
                            continue
                        differences = np.abs(fitted[:, None] - obs[None, :])
                        distances = (differences / tol).max(axis=2)
                        assignment = distances.argmin(axis=1)
                        if len(np.unique(assignment)) != n:
                            assignment = match_pairs(np.all(differences <= tol, axis=2))
                            if assignment is None:
                                continue
                        error = differences[np.arange(n), assignment].max(axis=0)
                        if np.all(error <= tol):
                            return finding("paired", seed, name, skip, n, error.max(), tol.max(), strength,
                                           layout=order, shift=shift.tolist(), scale=scale.tolist(),
                                           axis_error=error.tolist(), axis_tolerance=tol.tolist())
