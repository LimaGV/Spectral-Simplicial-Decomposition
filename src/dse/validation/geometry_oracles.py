"""Independent exact polygon clipping and exhaustive cover enumeration.

No production intersection, candidate, search or spectral functions are imported.
Polygon clipping intersects edges sequentially; production instead enumerates all
active constraint pairs. Both treat the binary64 input values as exact rationals.
"""

from fractions import Fraction
from itertools import combinations
from math import factorial

import numpy as np


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def polygon_clip(left, right):
    output, clip = [[tuple(Fraction(float(v)) for v in row) for row in s] for s in (left, right)]
    if _orient(*clip[:3]) < 0:
        clip.reverse()
    for a, b in zip(clip, clip[1:] + clip[:1], strict=True):
        incoming, output = output, []
        if not incoming:
            break
        previous = incoming[-1]
        for current in incoming:
            before, after = _orient(a, b, previous), _orient(a, b, current)
            if (before >= 0) != (after >= 0):
                t = before / (before - after)
                output.append(tuple(p + t * (q - p) for p, q in zip(previous, current, strict=True)))
            if after >= 0:
                output.append(current)
            previous = current
    unique = list(dict.fromkeys(output))
    if not unique:
        return {"exists": False, "dimension": -1, "measure": 0., "overlap": 0.}
    area = abs(sum(a[0] * b[1] - a[1] * b[0]
                   for a, b in zip(output, output[1:] + output[:1], strict=True))) / 2
    d = 2 if area else int(len(unique) > 1)
    smaller = min(abs(_orient(*[tuple(Fraction(float(v)) for v in row) for row in s])) / 2
                  for s in (left, right))
    return {"exists": True, "dimension": d, "measure": float(area), "overlap": float(area / smaller)}


def orthant_simplex_intersection(lower_a, side_a, lower_b, side_b):
    """Closed form for {x>=a, sum(x)<=sum(a)+s} in any dimension."""
    a, b = list(map(Fraction, lower_a)), list(map(Fraction, lower_b))
    side_a, side_b = Fraction(side_a), Fraction(side_b)
    remaining = min(sum(a) + side_a, sum(b) + side_b) - sum(map(max, a, b))
    d = len(a)
    if remaining < 0:
        return {"exists": False, "dimension": -1, "measure": 0., "overlap": 0.}
    measure = remaining**d / factorial(d)
    return {"exists": True, "dimension": d if remaining else 0,
            "measure": float(measure), "overlap": float((remaining / min(side_a, side_b))**d)}


def exhaustive_cover(cells, edges, overlaps, labels):
    """All 2**n candidate families, without branch-and-bound or cap search."""
    winner, best = None, None
    for count in range(1, len(cells) + 1):
        for ids in combinations(range(len(cells)), count):
            if set().union(*(set(cells[i]) for i in ids)) != set(range(labels)):
                continue
            worst = max((overlaps[i, j] for i, j in combinations(ids, 2)), default=0.)
            scores = [edges[i] for i in ids]
            key = (worst, count, -round(float(min(scores)), 12), -round(float(sum(scores)), 12), ids)
            if best is None or key < best:
                best, winner = key, ids
    return winner, best


def spectral_from_covariance(payoff):
    """Column loops and covariance eigenvalues, independent of production SVD."""
    p = np.asarray(payoff, dtype=float)
    columns = []
    for column in p.T:
        mean = sum(map(float, column)) / len(column)
        scale = (sum((float(v) - mean)**2 for v in column) / len(column))**.5
        constant = scale <= 1e-10 * max(1., max(map(abs, column)))
        z = np.zeros(len(column)) if constant else (column - mean) / scale
        z -= sum(z) / len(z)
        columns.append(z)
    z = np.array(columns).T
    eigenvalues = np.maximum(np.linalg.eigvalsh(z.T @ z)[::-1], 0.)
    # Covariance squares conditioning: tiny singular values below sqrt(eps) are
    # not independently rank-certified by this oracle. Compare resolved energy.
    eigenvalues[eigenvalues <= 1e-13 * max(1., eigenvalues[0])] = 0.
    energy = eigenvalues / eigenvalues.sum() if eigenvalues.sum() else eigenvalues
    positive = energy[energy > 0]
    entropy = float(-sum(positive * np.log(positive)))
    return {"Z": z, "energy": energy, "entropy": entropy,
            "effective_rank": float(np.exp(entropy)) if len(positive) else 0.}
