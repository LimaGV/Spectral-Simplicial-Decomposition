"""Intersection evidence for the encoded binary64 simplices, without random jitter.

Two-dimensional active-set enumeration uses exact rational arithmetic. In higher
dimensions the scaled, row-normalized LP supplies an interior witness; ambiguous
3D cases are resolved exactly, and unresolved higher-dimensional cases fail closed.
The overlap is ambient intersection volume divided by the smaller simplex volume.
"""

from dataclasses import dataclass, replace
from fractions import Fraction as F
from functools import lru_cache
from itertools import combinations
from math import factorial, sqrt

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import ConvexHull, HalfspaceIntersection, QhullError

from ._legacy.spectral import full_dimensional

INTERSECTION_CONFIRMED = "INTERSECTION_CONFIRMED"
DISJOINT_CONFIRMED = "DISJOINT_CONFIRMED"
NUMERICALLY_INCONCLUSIVE = "NUMERICALLY_INCONCLUSIVE"
DEGENERATE_SIMPLEX = "DEGENERATE_SIMPLEX"
INVALID_INPUT = "INVALID_INPUT"
OVERLAP_TOLERANCE = 1e-8


@dataclass(frozen=True)
class IntersectionResult:
    status: str
    exists: bool | None
    dimension: int | None
    measure: float | None
    overlap: float | None
    diagnostics: dict
    intrinsic_measure: float | None = None


class GeometryUnresolved(ArithmeticError):
    def __init__(self, result):
        self.result = result
        super().__init__(f"{result.status}: {result.diagnostics}")


def _det(matrix):
    if len(matrix) == 1:
        return matrix[0][0]
    return sum((-1)**j * matrix[0][j] * _det([row[:j] + row[j + 1:] for row in matrix[1:]])
               for j in range(len(matrix)))


def _solve(matrix, right):
    a = [list(row) + [value] for row, value in zip(matrix, right, strict=True)]
    n = len(a)
    for j in range(n):
        pivot = next((i for i in range(j, n) if a[i][j]), None)
        if pivot is None:
            return None
        a[j], a[pivot] = a[pivot], a[j]
        divisor = a[j][j]
        a[j] = [v / divisor for v in a[j]]
        for i in range(n):
            if i != j:
                factor = a[i][j]
                a[i] = [v - factor * w for v, w in zip(a[i], a[j], strict=True)]
    return tuple(row[-1] for row in a)


def _rank(rows, d):
    a = [list(row) for row in rows]
    r = 0
    for j in range(d):
        pivot = next((i for i in range(r, len(a)) if a[i][j]), None)
        if pivot is None:
            continue
        a[r], a[pivot] = a[pivot], a[r]
        for i in range(r + 1, len(a)):
            factor = a[i][j] / a[r][j]
            a[i] = [v - factor * w for v, w in zip(a[i], a[r], strict=True)]
        r += 1
    return r


def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _hull2(points):
    points = sorted(set(points))
    if len(points) <= 1:
        return points
    def half(sequence):
        out = []
        for point in sequence:
            while len(out) > 1 and _cross(out[-2], out[-1], point) <= 0:
                out.pop()
            out.append(point)
        return out
    return half(points)[:-1] + half(reversed(points))[:-1]


def _area(points):
    return abs(sum(a[0] * b[1] - a[1] * b[0]
                   for a, b in zip(points, points[1:] + points[:1], strict=True))) / 2


def _planes(vertices):
    d = len(vertices[0])
    # Each inverse row is a barycentric affine coordinate. Solve the transpose
    # separately using exact elimination, rather than a floating matrix inverse.
    matrix = [list(point) + [F(1)] for point in vertices]
    rows = []
    for i in range(d + 1):
        coordinate = _solve(matrix, [F(int(i == j)) for j in range(d + 1)])
        rows.append(tuple(-v for v in coordinate))
    return rows


def _value(plane, point):
    return sum(a * b for a, b in zip(plane[:-1], point, strict=True)) + plane[-1]


@lru_cache(maxsize=8192)
def _exact(left, right):
    a, b = [tuple(tuple(F(v) for v in row) for row in simplex) for simplex in (left, right)]
    d = len(a[0])
    planes = _planes(a) + _planes(b)
    vertices = set()
    for active in combinations(planes, d):
        point = _solve([row[:-1] for row in active], [-row[-1] for row in active])
        if point is not None and all(_value(row, point) <= 0 for row in planes):
            vertices.add(point)
    vertices = sorted(vertices)
    info = {"method": "exact rational active-set enumeration", "encoded_input": "binary64",
            "vertices": len(vertices), "active_sets": len(list(combinations(planes, d)))}
    if not vertices:
        return IntersectionResult(DISJOINT_CONFIRMED, False, -1, 0., 0., info, 0.)
    dimension = _rank([[v[j] - vertices[0][j] for j in range(d)] for v in vertices[1:]], d)
    volume = F(0)
    intrinsic = 1. if dimension == 0 else None
    if dimension == 1:
        intrinsic = max(sqrt(float(sum((x - y)**2 for x, y in zip(p, q, strict=True))))
                        for p, q in combinations(vertices, 2))
        if d == 1:
            volume = max(v[0] for v in vertices) - min(v[0] for v in vertices)
    if d == 2 and dimension == 2:
        volume = _area(_hull2(vertices))
    if d == 3 and dimension == 3:
        center = tuple(sum(v[j] for v in vertices) / len(vertices) for j in range(d))
        faces = set()
        for plane in planes:
            face = tuple(i for i, v in enumerate(vertices) if _value(plane, v) == 0)
            if len(face) < 3 or face in faces:
                continue
            faces.add(face)
            drop = max(range(d), key=lambda j: abs(plane[j]))
            axes = [j for j in range(d) if j != drop]
            projected = {tuple(vertices[i][j] for j in axes): vertices[i] for i in face}
            hull = [projected[v] for v in _hull2(projected)]
            for i in range(1, len(hull) - 1):
                volume += abs(_det([[v[j] - center[j] for j in range(d)]
                                    for v in (hull[0], hull[i], hull[i + 1])])) / 6
    smaller = min(abs(_det([[v[j] - s[0][j] for j in range(d)] for v in s[1:]]))
                  for s in (a, b)) / factorial(d)
    ratio = volume / smaller
    if not 0 <= ratio <= 1:
        raise ArithmeticError("Exact intersection is larger than an operand")
    if dimension == d:
        intrinsic = float(volume)
    info["exact_overlap"] = str(ratio)
    return IntersectionResult(INTERSECTION_CONFIRMED, True, dimension, float(volume),
                              float(ratio), info, intrinsic)


def _exact_result(left, right, diagnostics=None):
    key = sorted(tuple(sorted(tuple(map(float, row)) for row in simplex)) for simplex in (left, right))
    result = _exact(*key)
    info = {**(diagnostics or {}), **result.diagnostics}
    return replace(result, diagnostics=info)


def intersection(left, right, *, exact=False):
    """Return evidence, keeping contact distinct from positive ambient volume.

    Degeneracy follows the preserved candidate predicate (singular threshold
    1e-10*max(1,sigma_max)). An inconclusive result never supplies overlap zero.
    """
    try:
        left, right = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    except (TypeError, ValueError):
        return IntersectionResult(INVALID_INPUT, None, None, None, None, {"reason": "non-numeric input"})
    if (left.ndim != 2 or right.shape != left.shape or left.shape[1] < 1 or
            left.shape[0] != left.shape[1] + 1 or not np.isfinite(left).all() or not np.isfinite(right).all()):
        return IntersectionResult(INVALID_INPUT, None, None, None, None, {"reason": "finite (d+1,d) inputs required"})
    d = left.shape[1]
    if not all(full_dimensional(v) for v in (left, right)):
        return IntersectionResult(DEGENERATE_SIMPLEX, None, None, None, None,
                                  {"reason": "historical numerical admissibility threshold"})
    if d <= 2 or (exact and d == 3):
        return _exact_result(left, right)
    lower = np.maximum(left.min(axis=0), right.min(axis=0))
    upper = np.minimum(left.max(axis=0), right.max(axis=0))
    if np.any(lower > upper):
        return IntersectionResult(DISJOINT_CONFIRMED, False, -1, 0., 0., {"method": "separating coordinate bounds"}, 0.)
    joined = np.vstack((left, right))
    center, scale = joined.mean(axis=0), np.ptp(joined, axis=0)
    a, b = (left - center) / scale, (right - center) / scale
    planes = np.vstack([-np.linalg.inv(np.vstack((v.T, np.ones(d + 1)))) for v in (a, b)])
    planes /= np.linalg.norm(planes[:, :-1], axis=1)[:, None]
    result = linprog(np.r_[np.zeros(d), -1.],
                     A_ub=np.column_stack((planes[:, :-1], np.ones(len(planes)))),
                     b_ub=-planes[:, -1], bounds=[(None, None)] * d + [(0., None)],
                     method="highs", options={"primal_feasibility_tolerance": 1e-9,
                                              "dual_feasibility_tolerance": 1e-9})
    info = {"method": "scaled unit-normal Chebyshev LP and Qhull",
            "lp_status": int(result.status), "lp_success": bool(result.success),
            "lp_message": str(result.message), "condition": max(float(np.linalg.cond(v[1:] - v[0])) for v in (a, b))}
    def unresolved(reason):
        info["reason"] = reason
        return _exact_result(left, right, info) if d <= 3 else IntersectionResult(
            NUMERICALLY_INCONCLUSIVE, None, None, None, None, info)
    if not result.success or result.x is None:
        return unresolved("LP status alone is not an independent disjointness certificate")
    point, radius = result.x[:-1], float(result.x[-1])
    residual = float(np.max(planes[:, :-1] @ point + planes[:, -1] + radius))
    info.update(radius=radius, lp_primal_residual=residual)
    if radius <= 1e-11 or residual > 1e-9:
        return unresolved("no reliably strict interior witness")
    try:
        vertices = HalfspaceIntersection(planes, point).intersections
        residual = float(np.max(planes[:, :-1] @ vertices.T + planes[:, -1, None]))
        volume = float(ConvexHull(vertices).volume)
    except (QhullError, ValueError, FloatingPointError) as error:
        return unresolved(str(error))
    smaller = min(abs(np.linalg.det(v[1:] - v[0])) for v in (a, b)) / factorial(d)
    ratio = float(volume / smaller)
    info["vertex_residual"] = residual
    if not np.isfinite(ratio) or not 0 < ratio <= 1 + OVERLAP_TOLERANCE or residual > 1e-9:
        return unresolved("volume/residual consistency failed")
    ratio = 1. if ratio >= 1 - OVERLAP_TOLERANCE else ratio
    volume *= float(np.prod(scale))
    return IntersectionResult(INTERSECTION_CONFIRMED, True, d, volume, ratio, info, volume)


def intersection_fraction(left, right):
    """Protocol-compatible scalar interface; inconclusive/degenerate input raises."""
    result = intersection(left, right)
    if result.overlap is None:
        raise GeometryUnresolved(result)
    return 1. if result.overlap >= 1 - OVERLAP_TOLERANCE else result.overlap
