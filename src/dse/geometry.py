"""Historical candidate/cover rules with independently checked intersection evidence.

Archived modules remain byte-identical. The minimum-overlap search below retains
the historical cap search, CoverSearch and best_cover, including all tie breaks.
The old strict-interior margin is still exposed for historical comparisons; the
volume-overlap selector does not compute that unused alternative metric.
"""

from dataclasses import replace
from itertools import combinations

import numpy as np
from scipy.spatial.distance import cdist

from ._legacy.desc import CoverSearch, Geometry, best_cover, build_geometry, candidate_pool
from ._legacy.spectral import full_dimensional, intersection_margin
from .intersections import OVERLAP_TOLERANCE, intersection, intersection_fraction

__all__ = ["CoverSearch", "best_cover", "build_geometry", "intersection_fraction",
           "select_cover", "full_dimensional", "intersection_margin", "intersection",
           "overlap_geometry"]


def overlap_geometry(points):
    """Same exhaustive candidates/edges, without the unused strict-margin LPs."""
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or not 1 <= points.shape[1] < len(points) or not np.isfinite(points).all():
        raise ValueError("Expected finite anchors with 1 <= dimension < objective count")
    subsets, degenerate = [], []
    pool, exhaustive = candidate_pool(points, None, 0)
    for subset in pool:
        (subsets if full_dimensional(points[list(subset)]) else degenerate).append(subset)
    distances = cdist(points, points)
    edges = np.asarray([min(distances[i, j] for i, j in combinations(cell, 2)) for cell in subsets])
    return Geometry(points, subsets, edges, degenerate,
                    np.zeros((len(subsets), len(subsets))), exhaustive)


def _select_geometry(geometry, overlaps):
    weighted_geometry = replace(geometry, margins=overlaps)
    caps = np.unique(np.r_[0.0, overlaps[np.triu_indices(len(geometry.subsets), k=1)]])
    lower, upper = 0, len(caps)
    feasible = []
    while lower < upper:
        middle = (lower + upper) // 2
        covers = CoverSearch(weighted_geometry, tolerance=caps[middle]).minimum()
        if covers:
            upper, feasible = middle, covers
        else:
            lower = middle + 1
    selected = best_cover(feasible, geometry.edges)
    cells = tuple(geometry.subsets[i] for i in selected)
    if not cells:
        return cells, ()
    if set().union(*map(set, cells)) != set(range(len(geometry.points))):
        raise ArithmeticError("Search did not cover all objective labels")
    fractions = tuple(float(overlaps[i, j]) for i, j in combinations(selected, 2))
    if max(fractions, default=0.0) != caps[lower]:
        raise ArithmeticError("Winning cover does not attain the minimum overlap cap")
    return cells, fractions


def select_cover(points):
    geometry = overlap_geometry(points)
    overlaps = np.zeros_like(geometry.margins)
    vertices = [geometry.points[list(cell)] for cell in geometry.subsets]
    for i, j in combinations(range(len(vertices)), 2):
        # The scalar interface raises for inconclusive evidence; such a pair is
        # never written into the matrix as an invented zero.
        fraction = intersection_fraction(vertices[i], vertices[j])
        overlaps[i, j] = overlaps[j, i] = 0.0 if fraction <= OVERLAP_TOLERANCE else fraction
    return _select_geometry(geometry, overlaps)
