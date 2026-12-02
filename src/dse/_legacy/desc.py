"""Global selection of complete covers of projected objective anchors."""

from dataclasses import dataclass
from itertools import combinations
from math import ceil, comb

import numpy as np
from scipy.spatial import Delaunay, QhullError
from scipy.spatial.distance import cdist

from .spectral import full_dimensional, intersection_margin


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


@dataclass
class Geometry:
    points: np.ndarray
    subsets: list
    edges: np.ndarray
    degenerate: list
    margins: np.ndarray
    exhaustive: bool

    @property
    def dimension(self):
        return self.points.shape[1]

    @property
    def lower_bound(self):
        return ceil(len(self.points) / (self.dimension + 1))


def candidate_pool(points, limit, seed):
    m, d = points.shape
    k = d + 1
    if limit is None or comb(m, k) <= limit:
        return combinations(range(m), k), True
    # A triangulation offers geometrically compatible candidates. Add a
    # reproducible random sample to explore covers with fewer cells.
    rng = np.random.default_rng(seed)
    if d == 1:
        order = np.argsort(points[:, 0])
        mesh = zip(order[:-1], order[1:])
    else:
        try:
            mesh = Delaunay(points).simplices
        except QhullError:
            mesh = []
    pool = {tuple(sorted(map(int, cell))) for cell in mesh}
    pool = set(sorted(pool)[:limit // 2])
    while len(pool) < limit:
        pool.add(tuple(sorted(map(int, rng.choice(m, k, replace=False)))))
    return sorted(pool), False


def build_geometry(points, candidate_limit=None, seed=0):
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or not 1 <= points.shape[1] < len(points) or not np.isfinite(points).all():
        raise ValueError("Expected finite anchors with 1 <= dimension < objective count")
    subsets, degenerate = [], []
    pool, exhaustive = candidate_pool(points, candidate_limit, seed)
    for subset in pool:
        (subsets if full_dimensional(points[list(subset)]) else degenerate).append(subset)
    distances = cdist(points, points)
    edges = np.asarray([min(distances[i, j] for i, j in combinations(cell, 2))
                        for cell in subsets])
    vertices = [points[list(cell)] for cell in subsets]
    margins = np.zeros((len(subsets), len(subsets)))
    for i, j in combinations(range(len(subsets)), 2):
        margins[i, j] = margins[j, i] = intersection_margin(vertices[i], vertices[j])
    return Geometry(points, subsets, edges, degenerate, margins, exhaustive)


class CoverSearch:
    """Branch on the uncovered vertex with the fewest remaining candidates."""

    def __init__(self, geometry, tolerance=1e-8, allow_overlap=False, node_limit=None):
        self.geometry = geometry
        self.node_limit = node_limit
        self.nodes = 0
        self.truncated = False
        self.universe = (1 << len(geometry.points)) - 1
        self.masks = [sum(1 << i for i in cell) for cell in geometry.subsets]
        self.available = (1 << len(self.masks)) - 1
        self.incident = [sum(1 << j for j, mask in enumerate(self.masks) if mask & (1 << i))
                         for i in range(len(geometry.points))]
        self.compatible = [self.available ^ (1 << j) for j in range(len(self.masks))]
        if not allow_overlap:
            for i, j in zip(*np.where(np.triu(geometry.margins > tolerance, 1))):
                self.compatible[i] ^= 1 << int(j)
                self.compatible[j] ^= 1 << int(i)

    def covers(self, count):
        """Enumerate each feasible cover of this cardinality exactly once."""
        def visit(missing, pending, chosen, slots):
            self.nodes += 1
            if self.node_limit is not None and self.nodes > self.node_limit:
                self.truncated = True
                return
            if slots == 0:
                if missing == 0:
                    yield tuple(sorted(chosen))
                return
            if pending.bit_count() < slots:
                return
            if missing.bit_count() > slots * (self.geometry.dimension + 1):
                return
            choices = (min((pending & self.incident[i] for i in bits(missing)), key=int.bit_count)
                       if missing else pending)
            for i in bits(choices):
                pending ^= 1 << i
                yield from visit(missing & ~self.masks[i], pending & self.compatible[i],
                                 (*chosen, i), slots - 1)
                if self.truncated:
                    return

        yield from visit(self.universe, self.available, (), count)

    def minimum(self):
        """A minimum cover has at most m cells, each with a private vertex."""
        for count in range(self.geometry.lower_bound, min(len(self.masks), len(self.incident)) + 1):
            feasible = list(self.covers(count))
            if feasible or self.truncated:
                return feasible
        return []


def best_cover(pool, edges, *, balanced=False):
    """Rank by bottleneck then sum. For the balanced arm use edge-range only."""
    def key(cover):
        scores = edges[list(cover)]
        if balanced:
            return (round(float(np.ptp(scores)), 12), cover)
        return (-round(float(scores.min()), 12), -round(float(scores.sum()), 12), cover)

    return min(pool, key=key) if pool else ()


def scalable_cover(points, *, candidate_limit=128, node_limit=100_000, seed=0):
    """Bound candidate and search work, with a certified feasible incumbent if found."""
    if candidate_limit < 1 or node_limit < 1:
        raise ValueError("Search limits must be positive")
    geometry = build_geometry(points, candidate_limit, seed)
    search = CoverSearch(geometry, node_limit=node_limit)
    cover = best_cover(search.minimum(), geometry.edges)
    certified = geometry.exhaustive and not search.truncated
    status = ("optimal" if cover else "infeasible") if certified else (
        "feasible_bound" if cover else "unknown")
    return dict(status=status, subsets=[geometry.subsets[i] for i in cover],
                cardinality_lower_bound=geometry.lower_bound,
                cardinality_upper_bound=len(cover) if cover else None,
                max_min=float(min(geometry.edges[list(cover)])) if cover else None,
                max_min_upper_bound=float(cdist(points, points).max()),
                candidates=len(geometry.subsets), nodes=search.nodes)


def design(geometry, normalized, tolerance=1e-8):
    """All ablations share the same candidate cardinality and payoff anchors."""
    exact = CoverSearch(geometry, tolerance)
    compatible = exact.minimum()
    unrestricted = CoverSearch(geometry, allow_overlap=True)
    relaxed = unrestricted.minimum()
    edges = geometry.edges
    chosen = best_cover(compatible, edges)
    q = len(chosen)
    raw_distances = cdist(normalized, normalized)
    raw_edges = np.asarray([min(raw_distances[i, j] for i, j in combinations(cell, 2))
                            for cell in geometry.subsets])
    arms = dict(
        B=best_cover([(i,) for i in range(len(edges))], edges),
        C=chosen,
        D=best_cover(relaxed, edges),
        F=best_cover(compatible, edges, balanced=True),
        G=best_cover(compatible, raw_edges),
        Q=best_cover(list(exact.covers(q + 1)), edges) if q else (),
    )
    if q and len(arms["D"]) != q:
        arms["D-q"] = best_cover(list(unrestricted.covers(q)), edges)
    random_pool = compatible or relaxed
    return arms, random_pool, dict(
        q_lower_bound=geometry.lower_bound, q_optimal=q or None,
        disjoint_minimum_covers=len(compatible), unrestricted_minimum_covers=len(relaxed),
        search_nodes=exact.nodes, tolerance=tolerance,
        redundancy=q * (geometry.dimension + 1) - len(geometry.points) if q else None,
        status="optimal" if q else "infeasible",
    )
