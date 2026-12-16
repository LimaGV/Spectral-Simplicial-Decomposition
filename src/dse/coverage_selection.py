"""Experimental lexicographic full geometric cover; operational policy unchanged."""

from itertools import combinations
from time import perf_counter, process_time

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint

from .coverage_geometry import partition, CoverageUnresolved, EDGE_DECIMALS
from .geometry import overlap_geometry
from .intersections import OVERLAP_TOLERANCE

POLICY = "maximum-geometric-coverage-v1"


def candidate_complex(points, **options):
    geometry = overlap_geometry(points)
    if not geometry.exhaustive or not geometry.subsets:
        raise CoverageUnresolved("Exhaustive admissible candidates are required")
    complex_ = partition(
        [geometry.points[list(s)] for s in geometry.subsets], hull_points=geometry.points, **options
    )
    if not complex_.membership.any(axis=1).all():
        raise CoverageUnresolved("Not every hull cell has an admissible candidate witness")
    return geometry, complex_


def overlap_matrix(complex_):
    # Exactly the existing geometric definition: Vol(A intersect B)/min(Vol A,Vol B).
    count = len(complex_.simplices)
    result = np.zeros((count, count))
    for i, j in combinations(range(count), 2):
        value = complex_.volumes[complex_.membership[:, i] & complex_.membership[:, j]].sum()
        value /= min(complex_.simplex_volumes[i], complex_.simplex_volumes[j])
        if not -1e-8 <= value <= 1 + 1e-8:
            raise CoverageUnresolved("Invalid pairwise intersection volume")
        value = 0.0 if value <= OVERLAP_TOLERANCE else min(1.0, float(value))
        result[i, j] = result[j, i] = round(value, EDGE_DECIMALS)
    return result


def select_maximum_coverage(points, *, prepared=None, time_limit=120.0):
    """Prove coverage 1 first, then optimize five subordinate criteria in order.

    Every positive arrangement cell and every original label has a covering row.
    Exhaustive candidates already prove coverage 1 feasible (upper bound 1).
    MILP solves minimum max overlap, cardinality, bottleneck, sum, then index tie.
    Reported certification is discrete optimality WITH NUMERICAL geometry.
    """
    start, cpu = perf_counter(), process_time()
    geometry, complex_ = candidate_complex(points) if prepared is None else prepared
    n, m = len(geometry.subsets), len(geometry.points)
    overlaps = overlap_matrix(complex_)
    label_rows = np.array([[int(j in s) for s in geometry.subsets] for j in range(m)])
    coverage_rows = np.unique(complex_.membership.astype(float), axis=0)
    if not label_rows.any(axis=1).all():
        raise CoverageUnresolved("An original label has no admissible simplex")
    base = np.vstack((coverage_rows, label_rows))
    stages = []
    incumbent = tuple(range(n))

    def solve(objective, cap, *, allowed=None, count=None, sum_floor=None, fixes=None):
        nonlocal incumbent
        rows, lower, upper = list(base), [1.0] * len(base), [np.inf] * len(base)
        for i, j in combinations(range(n), 2):
            if overlaps[i, j] > cap:
                row = np.zeros(n)
                row[[i, j]] = 1
                rows.append(row)
                lower.append(-np.inf)
                upper.append(1.0)
        if count is not None:
            rows.append(np.ones(n))
            lower.append(float(count))
            upper.append(float(count))
        if sum_floor is not None:
            rows.append(np.round(geometry.edges, EDGE_DECIMALS))
            lower.append(sum_floor - 1e-9)
            upper.append(np.inf)
        lo, hi = np.zeros(n), np.ones(n)
        if allowed is not None:
            hi[~allowed] = 0
        for i, val in (fixes or {}).items():
            lo[i] = hi[i] = val
        tick = perf_counter()
        result = milp(
            np.asarray(objective, dtype=float),
            integrality=np.ones(n),
            bounds=Bounds(lo, hi),
            constraints=LinearConstraint(np.asarray(rows), lower, upper),
            options={"time_limit": time_limit, "mip_rel_gap": 0.0},
        )
        stages.append(
            dict(
                status=int(result.status),
                message=str(result.message),
                objective=None if result.fun is None else float(result.fun),
                dual_bound=getattr(result, "mip_dual_bound", None),
                gap=getattr(result, "mip_gap", None),
                wall_seconds=perf_counter() - tick,
            )
        )
        if result.status not in (0, 2) and result.x is not None:
            found = tuple(np.flatnonzero(np.asarray(result.x) > 0.5))
            valid = (
                bool(found)
                and (base[:, found].sum(axis=1) >= 1).all()
                and (count is None or len(found) == count)
                and (allowed is None or allowed[list(found)].all())
                and max((overlaps[i, j] for i, j in combinations(found, 2)), default=0) <= cap
                and all(int(i in found) == val for i, val in (fixes or {}).items())
                and (
                    sum_floor is None
                    or float(np.round(geometry.edges[list(found)], EDGE_DECIMALS).sum())
                    >= sum_floor - 2e-9
                )
            )
            if valid:
                incumbent = found
        if result.status not in (0, 2):
            raise CoverageUnresolved(f"MILP not certified; stage evidence: {stages[-1]}")
        if result.status == 2:
            return None
        chosen = tuple(np.flatnonzero(np.asarray(result.x) > 0.5))
        if not len(chosen) or not (base[:, chosen].sum(axis=1) >= 1).all():
            raise CoverageUnresolved("MILP incumbent failed independent binary coverage checks")
        if count is not None and len(chosen) != count:
            raise CoverageUnresolved("MILP cardinality mismatch")
        if max((overlaps[i, j] for i, j in combinations(chosen, 2)), default=0) > cap:
            raise CoverageUnresolved("MILP pair-conflict constraints violated")
        if (
            sum_floor is not None
            and float(np.round(geometry.edges[list(chosen)], EDGE_DECIMALS).sum())
            < sum_floor - 2e-9
        ):
            raise CoverageUnresolved("MILP edge-sum constraint failed independent verification")
        if any(int(i in chosen) != val for i, val in (fixes or {}).items()):
            raise CoverageUnresolved("MILP deterministic-index constraints violated")
        return chosen

    certified = True
    reason = None
    optimal_cap = None
    try:
        caps = np.unique(np.r_[0.0, overlaps[np.triu_indices(n, 1)]])
        low, high = 0, len(caps) - 1
        while low < high:
            mid = (low + high) // 2
            chosen = solve(np.zeros(n), caps[mid])
            if chosen is None:
                low = mid + 1
            else:
                high, incumbent = mid, chosen
        optimal_cap = float(caps[low])
        chosen = solve(np.ones(n), optimal_cap)
        if chosen is None:
            raise CoverageUnresolved("Proven feasible overlap cap unexpectedly infeasible")
        incumbent = chosen
        count = len(chosen)
        edge_values = np.unique(np.round(geometry.edges, EDGE_DECIMALS))
        low, high = 0, len(edge_values) - 1
        while low < high:
            mid = (low + high + 1) // 2
            chosen = solve(
                np.zeros(n),
                optimal_cap,
                allowed=np.round(geometry.edges, EDGE_DECIMALS) >= edge_values[mid],
                count=count,
            )
            if chosen is None:
                high = mid - 1
            else:
                low, incumbent = mid, chosen
        allowed = np.round(geometry.edges, EDGE_DECIMALS) >= edge_values[low]
        incumbent = solve(
            -np.round(geometry.edges, EDGE_DECIMALS), optimal_cap, allowed=allowed, count=count
        )
        best_sum = float(np.round(geometry.edges[list(incumbent)], EDGE_DECIMALS).sum())
        fixes = {}
        for i in range(n):
            if len([v for v in fixes.values() if v == 1]) == count:
                break
            if not allowed[i]:
                fixes[i] = 0
                continue
            trial = solve(
                np.zeros(n),
                optimal_cap,
                allowed=allowed,
                count=count,
                sum_floor=best_sum,
                fixes={**fixes, i: 1},
            )
            fixes[i] = int(trial is not None)
            if trial is not None:
                incumbent = trial
    except CoverageUnresolved as exc:
        certified, reason = False, str(exc)
    metrics = complex_.selected(incumbent)
    if metrics["coverage"] < 1 - 1e-8:
        raise CoverageUnresolved("Full-coverage incumbent did not independently cover the hull")
    groups = [list(geometry.subsets[i]) for i in incumbent]
    return dict(
        policy=POLICY,
        groups=groups,
        selected_indices=list(map(int, incumbent)),
        **metrics,
        candidate_count=len(geometry.subsets) + len(geometry.degenerate),
        admissible_count=n,
        degenerate_count=len(geometry.degenerate),
        minimum_edge=float(geometry.edges[list(incumbent)].min()),
        sum_minimum_edges=float(geometry.edges[list(incumbent)].sum()),
        coverage_lower_bound=metrics["coverage"],
        coverage_upper_bound=1.0,
        coverage_gap=max(0.0, 1.0 - metrics["coverage"]),
        optimal_overlap_cap=optimal_cap,
        certification=(
            "OPTIMAL_DISCRETE_WITH_NUMERICAL_GEOMETRY"
            if certified
            else "FEASIBLE_FULL_COVERAGE_SUBORDINATE_OPTIMALITY_UNRESOLVED"
        ),
        global_exact_rational_certificate=False,
        interruption_reason=reason,
        stages=stages,
        cpu_seconds=process_time() - cpu,
        wall_seconds=perf_counter() - start,
        no_decomposition=geometry.dimension == m - 1,
    )


def coverage_frontier(geometry, complex_, *, max_groups=None, time_limit=60.0):
    """Independent diagnostic max-volume-by-K; does not choose the main family."""
    n, a = len(geometry.subsets), len(complex_.cells)
    labels = np.array(
        [[int(j in s) for s in geometry.subsets] for j in range(len(geometry.points))]
    )
    weights = complex_.volumes / complex_.hull_volume
    rows = []
    for k in range(1, (max_groups or len(geometry.points)) + 1):
        # Binary y_atom can be one only when at least one chosen simplex covers it.
        matrix = np.vstack(
            (
                np.column_stack((labels, np.zeros((len(labels), a)))),
                np.r_[np.ones(n), np.zeros(a)],
                np.column_stack((complex_.membership, -np.eye(a))),
            )
        )
        lower = np.r_[np.ones(len(labels)), -np.inf, np.zeros(a)]
        upper = np.r_[np.full(len(labels), np.inf), k, np.full(a, np.inf)]
        clock = perf_counter()
        result = milp(
            np.r_[np.zeros(n), -weights],
            integrality=np.ones(n + a),
            bounds=Bounds(np.zeros(n + a), np.ones(n + a)),
            constraints=LinearConstraint(matrix, lower, upper),
            options={"time_limit": time_limit, "mip_rel_gap": 0.0},
        )
        chosen = None if result.x is None else tuple(np.flatnonzero(result.x[:n] > 0.5))
        achieved = None if chosen is None else complex_.selected(chosen)["coverage"]
        dual = getattr(result, "mip_dual_bound", None)
        rows.append(
            dict(
                max_groups=k,
                coverage=achieved,
                coverage_upper_bound=None if dual is None else min(1.0, float(-dual)),
                gap=None if achieved is None or dual is None else max(0.0, -dual - achieved),
                status=int(result.status),
                message=str(result.message),
                wall_seconds=perf_counter() - clock,
                groups=None if chosen is None else [list(geometry.subsets[i]) for i in chosen],
            )
        )
        if result.status == 0 and achieved is not None and achieved >= 1 - 1e-8:
            break
    return rows
