"""Disjoint-cell union measure; no optimizer, payoff construction or random jitter.

Coordinates are translated and uniformly scaled only inside the volume engine.
The original projected points and historical admissibility predicate are untouched.
Numerical geometry is verified by conservation and per-simplex reconstruction;
it is not an exact-rational geometric certificate.
"""

from dataclasses import dataclass
from itertools import combinations
from math import factorial
from time import perf_counter

import numpy as np
from scipy.spatial import ConvexHull, QhullError

PLANE_TOL = 1e-10
VERTEX_TOL = 1e-11
VOLUME_RTOL = 1e-8
EDGE_DECIMALS = 12
MAX_CELLS = 20000


class CoverageUnresolved(ArithmeticError):
    """Missing evidence is never a zero or full-coverage answer."""


def _unique(points):
    output = []
    for p in np.asarray(points):
        if not output or min(np.linalg.norm(p - q) for q in output) > VERTEX_TOL:
            output.append(p)
    return np.asarray(output)


def polytope_volume(points):
    points = np.asarray(points, dtype=float)
    d = points.shape[1]
    if d == 1:
        return float(np.ptp(points[:, 0]))
    try:
        return float(ConvexHull(points).volume)
    except QhullError as exc:
        raise CoverageUnresolved(f"Convex volume is inconclusive: {exc}") from exc


def simplex_volume(points):
    points = np.asarray(points, dtype=float)
    return float(abs(np.linalg.det(points[1:] - points[0])) / factorial(points.shape[1]))


def _equations(points):
    if points.shape[1] == 1:
        return np.array([[1.0, -points[:, 0].max()], [-1.0, points[:, 0].min()]])
    try:
        return ConvexHull(points).equations
    except QhullError as exc:
        raise CoverageUnresolved(f"Simplex facets are inconclusive: {exc}") from exc


def _clip(vertices, plane, negative=True):
    signed = vertices @ plane[:-1] + plane[-1]
    if not negative:
        signed = -signed
    kept = [v for v, s in zip(vertices, signed, strict=True) if s <= 0]
    # All genuine crossing edges occur among these pairs. Extra diagonal
    # intersections lie in the convex clipped polytope and cannot enlarge it.
    for i, j in combinations(range(len(vertices)), 2):
        if signed[i] * signed[j] < 0:
            kept.append(
                vertices[i] + signed[i] / (signed[i] - signed[j]) * (vertices[j] - vertices[i])
            )
    points = _unique(kept)
    if len(points) < vertices.shape[1] + 1:
        raise CoverageUnresolved("A transverse cut did not yield a full-dimensional cell")
    if points.shape[1] > 1:
        try:
            points = points[ConvexHull(points).vertices]
        except QhullError as exc:
            raise CoverageUnresolved("Transverse clipped cell is numerically unresolved") from exc
    return points


@dataclass
class CellComplex:
    simplices: tuple
    cells: list
    volumes: np.ndarray
    membership: np.ndarray
    hull_volume: float
    simplex_volumes: np.ndarray
    diagnostics: dict

    def selected(self, indices):
        indices = tuple(indices)
        if not indices:
            covered = np.zeros(len(self.cells), dtype=bool)
            counts = np.zeros(len(self.cells), dtype=int)
        else:
            counts = self.membership[:, indices].sum(axis=1)
            covered = counts > 0
        volume = float(self.volumes[covered].sum())
        coverage = volume / self.hull_volume
        if not -VOLUME_RTOL <= coverage <= 1 + VOLUME_RTOL:
            raise CoverageUnresolved("Union volume outside its enclosing hull")
        individual = self.simplex_volumes[list(indices)]
        overlaps = []
        for i, j in combinations(indices, 2):
            intersection = self.volumes[self.membership[:, i] & self.membership[:, j]].sum()
            ratio = float(intersection / min(self.simplex_volumes[i], self.simplex_volumes[j]))
            if not -VOLUME_RTOL <= ratio <= 1 + VOLUME_RTOL:
                raise CoverageUnresolved("Intersection is larger than a simplex")
            overlaps.append(min(1.0, max(0.0, ratio)))
        return dict(
            hull_volume=self.hull_volume,
            individual_volumes=individual.tolist(),
            sum_individual_volumes=float(individual.sum()),
            union_volume=volume,
            coverage=min(1.0, max(0.0, coverage)),
            uncovered_volume=float(self.volumes[~covered].sum()),
            uncovered_cell_indices=np.flatnonzero(~covered).tolist(),
            covered_cell_indices=np.flatnonzero(covered).tolist(),
            overlap_cell_indices=np.flatnonzero(counts > 1).tolist(),
            maximum_overlap=max(overlaps, default=0.0),
            mean_overlap=float(np.mean(overlaps)) if overlaps else 0.0,
            pair_overlaps=overlaps,
            volumetric_redundancy=float(individual.sum() - volume),
            geometry_status="NUMERICALLY_VERIFIED_DISJOINT_CELLS",
        )


def partition(simplices, *, hull_points=None, time_limit=120.0, max_cells=MAX_CELLS):
    """Refine the hull by all simplex facet planes, then sum disjoint cells.

    No Monte Carlo sampling, inclusion-exclusion truncation or Delaunay selection.
    Supports ambient d-volume, including d > 3; large arrangements fail closed.
    """
    start = perf_counter()
    simplices = tuple(np.asarray(s, dtype=float) for s in simplices)
    if not simplices or any(
        s.ndim != 2 or s.shape != simplices[0].shape or not np.isfinite(s).all() for s in simplices
    ):
        raise ValueError("Expected finite equal-size simplex arrays")
    d = simplices[0].shape[1]
    if simplices[0].shape[0] != d + 1:
        raise ValueError("A simplex needs d+1 vertices")
    from .geometry import full_dimensional

    if not all(full_dimensional(s) for s in simplices):
        raise CoverageUnresolved("Degenerate input under the unchanged admissibility predicate")
    hull = np.vstack(simplices) if hull_points is None else np.asarray(hull_points, dtype=float)
    center = hull.mean(axis=0)
    scale = float(max(np.linalg.norm(a - b) for a, b in combinations(hull, 2)))
    if not np.isfinite(scale) or scale <= 0:
        raise CoverageUnresolved("Zero or nonfinite hull extent")
    hp = _unique((hull - center) / scale)
    local = [(s - center) / scale for s in simplices]
    equations = [_equations(s) for s in local]
    hv = polytope_volume(hp)
    if hv <= 0:
        raise CoverageUnresolved("Hull has no verified positive ambient measure")
    sv = np.array([simplex_volume(s) for s in local])
    if np.any(sv <= 0):
        raise CoverageUnresolved("No positive simplex volume")
    planes = []
    for rows in equations:
        for row in rows:
            signed = hp @ row[:-1] + row[-1]
            if signed.min() >= -PLANE_TOL or signed.max() <= PLANE_TOL:
                continue
            row = row.copy()
            first = next(v for v in row[:-1] if abs(v) > PLANE_TOL)
            if first < 0:
                row = -row
            if not any(np.max(abs(row - p)) <= PLANE_TOL for p in planes):
                planes.append(row)
    cells = [hp]
    max_conservation_error = 0.0
    for plane in planes:
        if perf_counter() - start > time_limit:
            raise CoverageUnresolved(f"Arrangement time limit {time_limit}s; coverage unavailable")
        updated = []
        for cell in cells:
            signed = cell @ plane[:-1] + plane[-1]
            if signed.min() < -PLANE_TOL and signed.max() > PLANE_TOL:
                left, right = _clip(cell, plane), _clip(cell, plane, False)
                old = polytope_volume(cell)
                error = abs(polytope_volume(left) + polytope_volume(right) - old)
                max_conservation_error = max(max_conservation_error, error)
                if error > VOLUME_RTOL * hv:
                    raise CoverageUnresolved("A cell split failed volume conservation")
                updated.extend((left, right))
            else:
                updated.append(cell)
        cells = updated
        if len(cells) > max_cells:
            raise CoverageUnresolved(f"Arrangement cell limit {max_cells}; coverage unavailable")
    volumes = np.array([polytope_volume(c) for c in cells])
    if np.any(volumes <= 0) or abs(volumes.sum() - hv) > VOLUME_RTOL * hv:
        raise CoverageUnresolved("Hull partition did not conserve positive volume")
    membership = np.zeros((len(cells), len(simplices)), dtype=bool)
    for j, eq in enumerate(equations):
        for i, cell in enumerate(cells):
            signed = cell @ eq[:, :-1].T + eq[:, -1]
            witness = signed.mean(axis=0)
            inside = np.all(witness <= PLANE_TOL)
            # The representative is valid only if no facet crosses this cell's
            # interior. Near-boundary residuals are subject to the fixed tolerance.
            if any(v.min() < -PLANE_TOL and v.max() > PLANE_TOL for v in signed.T):
                raise CoverageUnresolved("Facet arrangement left a cell interior unsplit")
            membership[i, j] = inside
    reconstruction = volumes @ membership
    error = np.max(abs(reconstruction - sv))
    relative_simplex_error = np.max(abs(reconstruction - sv) / sv)
    if (
        np.any(reconstruction <= 0)
        or error > VOLUME_RTOL * hv
        or relative_simplex_error > VOLUME_RTOL
    ):
        raise CoverageUnresolved("Atom membership did not reconstruct positive simplex volumes")
    factor = scale**d
    return CellComplex(
        simplices,
        [c * scale + center for c in cells],
        volumes * factor,
        membership,
        hv * factor,
        sv * factor,
        dict(
            method="all-facet hyperplane arrangement; convex disjoint cells",
            dimension=d,
            cells=len(cells),
            internal_planes=len(planes),
            plane_tolerance=PLANE_TOL,
            vertex_tolerance=VERTEX_TOL,
            volume_relative_tolerance=VOLUME_RTOL,
            maximum_split_residual=max_conservation_error / hv,
            simplex_reconstruction_residual=float(error / hv),
            maximum_relative_simplex_error=float(relative_simplex_error),
            hull_conservation_residual=float(abs(volumes.sum() - hv) / hv),
            uniform_internal_scale=scale,
            coordinate_perturbations=False,
            wall_seconds=perf_counter() - start,
        ),
    )
