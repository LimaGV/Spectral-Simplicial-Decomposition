"""Decision-space diagnostics for vertex distances and supporting-line distances.

These are geometric proofs/diagnostics, not new optimizer runs or benchmark
response queries. In particular MaF9 local Pareto sets are NOT anchor hulls.
"""

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import ConvexHull

from .coverage_geometry import partition, CoverageUnresolved


def polygon_vertices(m=8):
    angles = np.pi / 2 - np.arange(1, m + 1) * 2 * np.pi / m
    return np.column_stack((np.cos(angles), np.sin(angles)))


def maf8_local_union(groups, vertices=None):
    """Euclidean-distance local PS = convex hull of the selected target vertices.

    Outside that hull, orthogonal projection strictly decreases every distance.
    Inside, a convex combination of squared distances certifies efficiency.
    The decision box contains these hulls, so the proof is globally applicable.
    """
    vertices = polygon_vertices() if vertices is None else np.asarray(vertices)
    triangles, polygons = [], []
    for group in groups:
        p = vertices[list(group)]
        p = p[ConvexHull(p).vertices]
        polygons.append(p.tolist())
        triangles.extend(np.array([p[0], p[i], p[i + 1]]) for i in range(1, len(p) - 1))
    complex_ = partition(triangles, hull_points=vertices)
    return dict(
        **complex_.selected(range(len(triangles))),
        local_polygons=polygons,
        local_ps_characterization="ANALYTIC: convex hull of Euclidean target vertices",
        area_status="NUMERICAL_UNION_WITH_ANALYTIC_MAF8_CHARACTERIZATION",
    ), complex_


def maf9_interior_certificate(group, vertices=None):
    """Certify the area of local PS intersected with the ORIGINAL octagon.

    Inside P all absolute line distances have the same affine branch. A triple
    whose inward normals positively spans R2 makes every x in P globally
    efficient: a strictly positive weighted sum reaches its global lower bound.
    Otherwise a common descent direction dominates every interior x by a small
    feasible displacement within P. Boundary sets have area zero. Feasibility
    outside P cannot invalidate either proof; no exterior PS is characterized.
    """
    vertices = polygon_vertices() if vertices is None else np.asarray(vertices)
    if len(vertices) != 8 or len(group) != 3 or len(set(group)) != 3:
        raise ValueError("This analytic certificate is scoped to three of eight line objectives")
    edges = np.roll(vertices, -1, axis=0) - vertices
    normals = np.column_stack((-edges[:, 1], edges[:, 0]))
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    constants = -np.sum(normals * vertices, axis=1)
    signs = np.where(constants < 0, -1.0, 1.0)
    normals *= signs[:, None]
    constants *= signs
    selected = normals[list(group)]
    labels = sorted(group)
    gaps = np.diff(labels + [labels[0] + 8])
    positive_span = int(max(gaps)) < 4  # Exact combinatorics of the regular octagon.
    if positive_span:
        weights = np.linalg.solve(np.vstack((selected.T, np.ones(3))), [0.0, 0.0, 1.0])
        if min(weights) <= 1e-10 or np.max(abs(weights @ selected)) > 1e-10:
            raise CoverageUnresolved("Positive spanning certificate failed numerical verification")
        witness = dict(positive_weights=weights.tolist(), descent_direction=None)
    else:
        result = linprog(
            selected.sum(axis=0),
            A_ub=selected,
            b_ub=np.zeros(3),
            bounds=[(-1, 1), (-1, 1)],
            method="highs",
        )
        if (
            not result.success
            or max(selected @ result.x) > 1e-9
            or sum(selected @ result.x) >= -1e-8
        ):
            raise CoverageUnresolved("Common descent direction has no verified witness")
        witness = dict(
            positive_weights=None,
            descent_direction=result.x.tolist(),
            directional_derivatives=(selected @ result.x).tolist(),
        )
    return dict(
        group=list(group),
        covers_entire_original_polygon=positive_span,
        original_polygon_area_fraction=1.0 if positive_span else 0.0,
        maximum_cyclic_label_gap=int(max(gaps)),
        inward_normals=selected.tolist(),
        line_constants=constants[list(group)].tolist(),
        **witness,
        certification="ANALYTIC_ORIGINAL_POLYGON_INTERIOR_AREA",
        boundary_characterization="not claimed; zero two-dimensional measure",
        exterior_local_ps="not characterized",
    )


def maf9_original_polygon_coverage(groups):
    records = [maf9_interior_certificate(g) for g in groups]
    full = any(r["covers_entire_original_polygon"] for r in records)
    return dict(
        coverage=1.0 if full else 0.0,
        groups=records,
        certification="ANALYTIC_ORIGINAL_POLYGON_INTERIOR_AREA",
        local_ps_is_anchor_hull=False,
        scope="area of union of global local-Pareto sets intersected with original P",
        full_feasible_domain_ps_characterized=False,
    )
