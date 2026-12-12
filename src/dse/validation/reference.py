"""Paper-derived scalar oracle; no imports from dse.maf or PlatEMO translations.

Cheng et al. 2017, DOI 10.1007/s40747-017-0039-7, equations 11-13,
16-17 and 38-40. Explicit errata conventions: pi in MaF6, n=D in MaF13.
MOEA's Java implementation is an additional cross-language check, not a second
independent definition: its documentation explicitly references PlatEMO.
"""

import math
from decimal import Decimal, localcontext
from functools import lru_cache

import numpy as np


def vertices(m=8):
    return np.array([(math.sin(2 * math.pi * k / m), math.cos(2 * math.pi * k / m))
                     for k in range(1, m + 1)])


def scalar_objectives(number, x, m=8, *, literal_paper_maf6=False):
    x = list(map(float, x))
    if number == 6:
        g = math.fsum((v - .5)**2 for v in x[m - 1:])
        coefficient = 1. if literal_paper_maf6 else math.pi
        theta = [math.pi * x[0] / 2] + [
            coefficient * (1 + 2 * g * x[j]) / (4 * (1 + g)) for j in range(1, m - 1)]
        output = []
        for i in range(m):
            value = (1 + 100 * g) * math.prod(math.cos(t) for t in theta[:m - i - 1])
            if i:
                value *= math.sin(theta[m - i - 1])
            output.append(value)
        return output
    if number in {8, 9}:
        v = vertices(m)
        if number == 8:
            return [math.hypot(x[0] - a, x[1] - b) for a, b in v]
        # A supporting line has outward unit normal at the mean vertex angle.
        apothem = math.cos(math.pi / m)
        return [abs(x[0] * math.sin(2 * math.pi * (k + .5) / m) +
                    x[1] * math.cos(2 * math.pi * (k + .5) / m) - apothem)
                for k in range(1, m + 1)]
    if number == 13:
        d = len(x)
        residual = {j: x[j - 1] - 2 * x[1] * math.sin(2 * math.pi * x[0] + j * math.pi / d)
                    for j in range(3, d + 1)}
        groups = [[j for j in residual if j % 3 == k] for k in (1, 2, 0)]
        if any(not g for g in groups):
            raise ValueError("Empty MaF13 index set")
        base = [math.sin(math.pi * x[0] / 2),
                math.cos(math.pi * x[0] / 2) * math.sin(math.pi * x[1] / 2),
                math.cos(math.pi * x[0] / 2) * math.cos(math.pi * x[1] / 2)]
        f = [v + 2 * math.fsum(residual[j]**2 for j in group) / len(group)
             for v, group in zip(base, groups, strict=True)]
        j4 = [j for j in residual if j >= 4]
        extra = f[0]**2 + f[1]**10 + f[2]**10 + 2 * math.fsum(residual[j]**2 for j in j4) / len(j4)
        return f + [extra] * (m - 3)
    raise ValueError(number)


@lru_cache
def invalid_regions(m=8):
    """Construct all unordered, nonadjacent, nonparallel line pairs from the paper.

    Independent of the production head/tail loop, PIP ray casting and matrix solve.
    For equal offsets r, intersection is r*(n_i+n_j)/(1+dot(n_i,n_j)).
    Keep the full nonconvex reflected chain; a convex hull would fill excluded
    concavities and incorrectly enlarge the infeasible domain.
    """
    v = vertices(m)
    normals = np.array([(math.sin(2 * math.pi * (k + .5) / m),
                         math.cos(2 * math.pi * (k + .5) / m)) for k in range(1, m + 1)])
    r = math.cos(math.pi / m)
    regions = []
    for i in range(m):
        for j in range(i + 1, m):
            separation = min(j - i, m - (j - i))
            if separation <= 1 or abs(1 + normals[i] @ normals[j]) < 1e-12:
                continue
            left, right = (i, j) if j - i < m / 2 else (j, i + m)
            chain = v[np.arange(left + 1, right + 1) % m]
            center = r * (normals[i] + normals[j]) / (1 + normals[i] @ normals[j])
            regions.append(np.vstack((chain, 2 * center - chain)))
    return tuple(regions)


def paper_invalid(x, m=8, tolerance=1e-10):
    x = np.atleast_2d(np.asarray(x, dtype=float))
    bad = np.zeros(len(x), dtype=bool)
    for vertices in invalid_regions(m):
        a = vertices[None, :, :] - x[:, None, :]
        b = np.roll(a, -1, axis=1)
        winding = np.arctan2(a[:, :, 0] * b[:, :, 1] - a[:, :, 1] * b[:, :, 0],
                              np.sum(a * b, axis=2)).sum(axis=1)
        interior = np.abs(winding) > math.pi
        bad |= interior & (_polygon_boundary_distance(x, vertices) > tolerance)
    return bad


def boundary_distance(x, m=8):
    x = np.atleast_2d(np.asarray(x, dtype=float))
    return np.min(np.column_stack([_polygon_boundary_distance(x, vertices)
                                   for vertices in invalid_regions(m)]), axis=1)


def _polygon_boundary_distance(x, vertices):
    start, end = vertices, np.roll(vertices, -1, axis=0)
    edge = end - start
    displacement = x[:, None, :] - start[None, :, :]
    t = np.clip(np.sum(displacement * edge, axis=2) / np.sum(edge * edge, axis=1), 0, 1)
    return np.linalg.norm(displacement - t[:, :, None] * edge, axis=2).min(axis=1)


def octagon_decimal_distances(x):
    """80-digit radical formula for the regular octagon, with exact binary64 inputs."""
    with localcontext() as context:
        context.prec = 80
        two = Decimal(2)
        c, s = (two + two.sqrt()).sqrt() / 2, (two - two.sqrt()).sqrt() / 2
        normals = [(c, s), (c, -s), (s, -c), (-s, -c),
                   (-c, -s), (-c, s), (-s, c), (s, c)]
        a, b = map(lambda value: Decimal.from_float(float(value)), x)
        return [abs(a * nx + b * ny - c) for nx, ny in normals]
