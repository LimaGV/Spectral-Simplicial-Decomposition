"""Payoff geometry. Objective and row indices are zero-based internally."""

from dataclasses import dataclass
from itertools import combinations
from math import ceil, floor

import numpy as np
from scipy.optimize import linprog
from scipy.spatial.distance import cdist

TOL = 1e-10


@dataclass
class Spectrum:
    normalized: np.ndarray
    constant: np.ndarray
    singular: np.ndarray
    energy: np.ndarray
    basis: np.ndarray
    rank: int
    entropy: float
    effective_rank: float
    dimensions: dict

    def project(self, dimension):
        if not 1 <= dimension <= self.rank:
            raise ValueError(f"Invalid projection dimension {dimension} for rank {self.rank}")
        return self.normalized @ self.basis[:, :dimension]


def canonical_basis(vectors, singular, rank):
    """Resolve tied singular spaces against a fixed real Fourier basis."""
    size = len(vectors)
    angles = 2 * np.pi * np.arange(size) / size
    probes = [probe for frequency in range(1, (size + 1) // 2)
              for probe in (np.cos(frequency * angles), np.sin(frequency * angles))]
    if size % 2 == 0:
        probes.append(np.cos((size // 2) * angles))
    probes.append(np.ones(size))
    basis = []
    start = 0
    while start < rank:
        end = start + 1
        while end < rank and abs(singular[end] - singular[start]) <= TOL * singular[0]:
            end += 1
        space = vectors[:, start:end]
        projector = space @ space.T
        block = []
        for probe in probes:
            vector = projector @ probe
            for previous in block:
                vector -= previous @ vector * previous
            norm = np.linalg.norm(vector)
            if norm > TOL:
                block.append(vector / norm)
            if len(block) == end - start:
                break
        if len(block) != end - start:
            raise ArithmeticError("Could not resolve a repeated singular space")
        basis.extend(block)
        start = end
    return np.column_stack(basis) if basis else np.empty((len(vectors), 0))


def decompose(payoff):
    payoff = np.asarray(payoff, dtype=float)
    if payoff.ndim != 2 or payoff.shape[0] != payoff.shape[1] or not np.isfinite(payoff).all():
        raise ValueError("Payoff must be a finite square matrix")
    scale = payoff.std(axis=0, ddof=0)
    constant = scale <= TOL * np.maximum(1, np.abs(payoff).max(axis=0))
    z = np.divide(payoff - payoff.mean(axis=0), scale, out=np.zeros_like(payoff),
                  where=~constant)
    z -= z.mean(axis=0)
    _, singular, vt = np.linalg.svd(z, full_matrices=False)
    rank = int(np.count_nonzero(singular > TOL * singular[0]))
    energy = np.zeros_like(singular)
    entropy, effective, dimensions = 0.0, 0.0, {}
    if rank:
        energy[:rank] = singular[:rank] ** 2
        energy /= energy.sum()
        entropy = float(-np.sum(energy[:rank] * np.log(energy[:rank])))
        effective = float(np.exp(entropy))
        rounded = round(effective, 12)
        dimensions = {key: min(max(1, value), rank, len(payoff) - 1)
                      for key, value in (("ceil", ceil(rounded)), ("floor", floor(rounded)),
                                         ("nearest", floor(rounded + 0.5)))}
    return Spectrum(z, constant, singular, energy, canonical_basis(vt.T, singular, rank),
                    rank, entropy, effective, dimensions)


def simplex_scores(points, cardinality):
    distances = cdist(points, points)
    return distances, {
        subset: min(distances[i, j] for i, j in combinations(subset, 2))
        for subset in combinations(range(len(points)), cardinality)
    }


def best_subset(scores):
    maximum = max(scores.values())
    return min(subset for subset, score in scores.items()
               if maximum - score <= TOL * max(1, maximum))


def full_dimensional(vertices):
    edges = vertices[1:] - vertices[0]
    singular = np.linalg.svd(edges, compute_uv=False)
    return singular[-1] > TOL * max(1, singular[0])


def intersection_margin(left, right):
    """Maximize a common lower bound on both sets of barycentric weights."""
    k, d = left.shape
    if k != d + 1 or right.shape != left.shape:
        raise ValueError("Expected two d-dimensional simplexes with d+1 vertices")
    if not (full_dimensional(left) and full_dimensional(right)):
        return 0.0
    if np.any(np.minimum(left.max(axis=0), right.max(axis=0))
              <= np.maximum(left.min(axis=0), right.min(axis=0))):
        return 0.0
    if d == 1:
        ends = np.sort(np.column_stack((left, right)), axis=0)
        lower, upper = ends
        return float(min(.5, (upper - lower[::-1]).min() / (upper - lower).sum()))
    equality = np.zeros((d + 2, 2 * k + 1))
    joined = np.vstack((left, right))
    center = joined.mean(axis=0)
    scale = np.ptp(joined, axis=0)
    equality[:d, :k] = ((left - center) / scale).T
    equality[:d, k:2 * k] = -((right - center) / scale).T
    equality[d, :k], equality[d + 1, k:2 * k] = 1, 1
    inequality = np.column_stack((-np.eye(2 * k), np.ones(2 * k)))
    result = linprog(np.r_[np.zeros(2 * k), -1], A_eq=equality,
                     b_eq=np.r_[np.zeros(d), 1, 1], A_ub=inequality,
                     b_ub=np.zeros(2 * k), bounds=(0, None), method="highs",
                     options={"primal_feasibility_tolerance": 1e-9,
                              "dual_feasibility_tolerance": 1e-9})
    if result.status == 2:
        return 0.0
    if not result.success:
        raise ArithmeticError(f"Simplex intersection LP failed: {result.message}")
    return float(result.x[-1])


def interiors_overlap(left, right, tolerance=1e-8):
    return intersection_margin(left, right) > tolerance


def sequential_simplexes(points, scores, limit):
    first = best_subset(scores)
    if not full_dimensional(points[list(first)]):
        return (first,), "max-min inicial afim-degenerado"
    accepted = [first]
    pending = {subset: score for subset, score in scores.items() if subset != first}
    while pending and len(accepted) < limit:
        candidate = best_subset(pending)
        del pending[candidate]
        vertices = points[list(candidate)]
        if full_dimensional(vertices) and all(
            not interiors_overlap(vertices, points[list(previous)]) for previous in accepted
        ):
            accepted.append(candidate)
    reason = "limite do protocolo" if len(accepted) == limit else "candidatos compatíveis esgotados"
    return tuple(accepted), reason
