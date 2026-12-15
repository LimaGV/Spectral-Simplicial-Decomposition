"""Certified efficient anchors selected in fixed original objective coordinates.

Payoff selection never reads spectra, projected geometry, IGD+ or hypervolume.
The historical spectral and cover kernels run only after the payoff is chosen.
"""

import hashlib
import importlib.metadata
import json
from itertools import combinations, permutations
from pathlib import Path
from time import perf_counter, process_time

import numpy as np

from ._legacy.problems import axis_decisions
from .anchors import analytic_anchors, maf13_link, wfg4_axis_decisions
from .budget import Ledger
from .checkpoint import atomic_json, fingerprint
from .dtlz1_validation import front_decisions
from .environment import ROOT
from .geometry import full_dimensional, select_cover
from .metrics import normalize
from .spectral import decompose

POLICY = "adaptive-dsc-maximin-v1"
ACTIVE = ("dtlz1", "dtlz2", "dtlz5", "wfg3", "wfg4", "maf8", "maf9", "maf13")
ALGORITHMS = ("NSGA-II", "NSGA-III", "MOEA/D")
DEFAULT_STORE = "reports/validation/adaptive_dsc/frozen_payoffs/portable-v1"
TIE_POLICY = "certified-zero-residual-nearest-shape-center-then-lexicographic-v1"
KERNELS = (
    "adaptive_dsc.py",
    "dtlz1_validation.py",
    "problems.py",
    "maf.py",
    "anchors.py",
    "spectral.py",
    "_legacy/spectral.py",
    "geometry.py",
    "_legacy/desc.py",
    "intersections.py",
)


def source_identity(spec):
    return {
        "spec": fingerprint(spec),
        "packages": {
            name: importlib.metadata.version(name) for name in ("numpy", "scipy", "pymoo")
        },
        "kernel": fingerprint(
            {
                name: hashlib.sha256((ROOT / "src/dse" / name).read_bytes()).hexdigest()
                for name in KERNELS
            }
        ),
    }


def minimum_distance(payoff, ideal, nadir):
    z = normalize(payoff, ideal, nadir)
    return min(float(np.linalg.norm(z[i] - z[j])) for i, j in combinations(range(8), 2))


def distinct_anchors(f):
    representatives = []
    for row in f:
        if not any(np.allclose(row, other, atol=1e-10, rtol=1e-10) for other in representatives):
            representatives.append(row)
    return len(representatives)


def certify(name, problem, objective, x, f):
    """Analytic family membership proves global optimality AND global efficiency.

    An objective residual alone, or nondominance in a finite sample, never suffices.
    The opposite-line triangle inequalities prove MaF9 polygon points efficient
    against every point of R^2, including feasible points outside the polygon.
    """
    x, f = np.asarray(x), np.asarray(f)
    feasible = (
        x.shape == (problem.n_var,)
        and np.isfinite(x).all()
        and np.all(x >= problem.xl - 1e-12)
        and np.all(x <= problem.xu + 1e-12)
    )
    lower = 1 / 16 if name == "maf13" and objective >= 3 else 0.0
    member, proof = False, ""
    if name in {"dtlz1", "dtlz2", "dtlz5"}:
        member = bool(np.all(x[7:] == 0.5))
        if name == "dtlz1":
            zero_face = (
                np.any(x[:7] == 0)
                if objective == 0
                else np.any(x[: 7 - objective] == 0) or x[7 - objective] == 1
            )
        elif name == "dtlz2":
            zero_face = (
                np.any(x[:7] == 1)
                if objective == 0
                else np.any(x[: 7 - objective] == 1) or x[7 - objective] == 0
            )
        else:
            zero_face = x[0] == (0 if objective == 7 else 1)
        member = bool(member and zero_face)
        proof = (
            "g>=0; zero-distance simplex has constant sum=1/2"
            if name == "dtlz1"
            else "g>=0; zero-distance nonnegative sphere has squared norm=1"
        )
    elif name == "wfg4":
        member = any(np.array_equal(x, row) for row in wfg4_axis_decisions(problem))
        proof = "nonnegative distance; zero-distance scaled unit sphere; normalized squared norm>=1"
    elif name == "wfg3":
        canonical = analytic_anchors(name, problem)[0]
        width = problem.k // 7
        member = bool(
            np.array_equal(x[:width], canonical[objective, :width])
            and np.array_equal(x[problem.k :], canonical[objective, problem.k :])
        )
        proof = "zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum"
    elif name == "maf8":
        # Serialized sin/cos coordinates differ by a few ulps across libm
        # implementations. This matches the analytic vertex encoding only;
        # generation still uses the exact canonical vertex, never perturbations.
        member = bool(np.allclose(x, problem.vertices[objective], atol=2e-14, rtol=0))
        proof = "nonnegative vertex distance; zero fixes unique decision, hence globally efficient"
    elif name == "maf9":
        a, b = problem.vertices[objective], problem.vertices[(objective + 1) % 8]
        t = float((x - a) @ (b - a) / np.sum((b - a) ** 2))
        member = bool(-1e-12 <= t <= 1 + 1e-12 and np.linalg.norm(x - a - t * (b - a)) < 1e-12)
        proof = "edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator"
    elif name == "maf13":
        a, b = x[:2]
        member = bool(np.allclose(x, maf13_link(a, b), atol=2e-14, rtol=0))
        if objective >= 3:
            member = member and a == 0 and b == 0.5
        else:
            member = member and (
                a == 0 if objective == 0 else a == 1 or b == (0 if objective == 1 else 1)
            )
        proof = "nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2"
    attained = bool(f.shape == (8,) and np.isfinite(f).all() and abs(f[objective] - lower) <= 1e-9)
    return dict(
        objective=objective,
        lower_bound=lower,
        attained=attained,
        global_optimality=bool(feasible and member and attained),
        global_pareto_efficiency=bool(feasible and member and attained),
        family_member=bool(member),
        feasible=bool(feasible),
        proof=proof,
        accepted=bool(feasible and member and attained),
    )


def candidate_matrices(name, problem):
    """Families/ties fixed in docs before preparation; no geometry enters here."""
    if name in {"dtlz1", "dtlz2", "wfg4"}:
        axes = (
            front_decisions(0.5 * np.eye(8))
            if name == "dtlz1"
            else axis_decisions(problem, False)
            if name == "dtlz2"
            else wfg4_axis_decisions(problem)
        )
        mapping = next(p for p in permutations(range(8)) if all(i != p[i] for i in range(8)))
        yield "lexicographic_derangement", axes[list(mapping)], 0
        # Other admissible assignments check symmetry, with no privileged objective.
        for offset in range(1, 8):
            yield f"cyclic_axes_{offset}", axes[(np.arange(8) + offset) % 8], offset
    elif name == "maf9":
        a, b = problem.vertices, np.roll(problem.vertices, -1, axis=0)
        for j, t in enumerate(np.linspace(0.0, 1.0, 33)):
            yield f"pareto_edge_fraction_{j}_of_32", a + t * (b - a), j
    elif name == "maf13":
        canonical = analytic_anchors(name, problem)[0]
        yield "nearest_shape_center", canonical, 0
        for j, t in enumerate(np.linspace(0.0, 1.0, 33)):
            x = canonical.copy()
            x[:3] = [maf13_link(0.0, t), maf13_link(t, 0.0), maf13_link(t, 1.0)]
            yield f"residual_zero_minimum_faces_{j}_of_32", x, j + 1
        x = canonical.copy()
        x[:3] = [maf13_link(0.0, 0.0), maf13_link(1.0, 0.5), maf13_link(0.0, 1.0)]
        yield "three_distinct_axes_plus_shared_extra_optimum", x, 34
    elif name == "dtlz5":
        x = np.full((8, problem.n_var), 0.5)
        x[:7, 0], x[7, 0] = 1.0, 0.0
        yield "zero_distance_nearest_center", x, 0
    else:
        yield "unique_efficient_objective_vectors", analytic_anchors(name, problem)[0], 0


def select_original(candidates, ideal, nadir):
    valid = [r for r in candidates if all(c["accepted"] for c in r["anchors"])]
    if not valid:
        raise ArithmeticError("No globally certified efficient payoff")
    for row in valid:
        row["minimum_original_distance"] = minimum_distance(row["payoff"], ideal, nadir)
    largest = max(r["minimum_original_distance"] for r in valid)
    tied = [r for r in valid if r["minimum_original_distance"] >= largest - 1e-12]
    return min(tied, key=lambda r: (r["tie_order"], r["origin"]))


def adaptive_geometry(payoff):
    spectrum = decompose(payoff)
    if not spectrum.rank:
        return dict(
            status="BLOCKED", reason="zero-rank payoff; coincident anchors retained", groups=[]
        )
    d = spectrum.dimensions["ceil"]
    points = spectrum.project(d)
    base = dict(
        dimension=d,
        rank=spectrum.rank,
        singular=spectrum.singular.tolist(),
        energy=spectrum.energy.tolist(),
        entropy=spectrum.entropy,
        effective_rank=spectrum.effective_rank,
        projection=points.tolist(),
        normalized=spectrum.normalized.tolist(),
    )
    if d == 7:
        groups, overlaps = (tuple(range(8)),), ()
        reason = "d=m-1: one group; no decomposition"
    else:
        groups, overlaps = select_cover(points)
        reason = "d<m-1: unchanged minimum-overlap simplicial selector"
    if (
        not groups
        or set().union(*map(set, groups)) != set(range(8))
        or not all(len(g) == d + 1 and full_dimensional(points[list(g)]) for g in groups)
    ):
        return dict(
            **base,
            status="BLOCKED",
            reason="no robust full cover; no artificial separation",
            groups=[],
        )
    edge = min(
        float(np.linalg.norm(points[i] - points[j])) for g in groups for i, j in combinations(g, 2)
    )
    return dict(
        **base,
        status="VALID",
        reason=reason,
        decomposed=d < 7,
        groups=[list(g) for g in groups],
        n_groups=len(groups),
        overlaps=list(overlaps),
        maximum_overlap=max(overlaps, default=0.0),
        minimum_edge=edge,
    )


def prepare(name, problem, ideal, nadir):
    if name not in ACTIVE:
        raise ValueError("Inactive adaptive DSC benchmark")
    start, cpu = perf_counter(), process_time()
    ledger, rows = Ledger(4096), []
    for origin, x, order in candidate_matrices(name, problem):
        f, g, h = ledger.evaluate(problem, x, "efficient_anchor_candidate_verification")
        if (g.size and np.any(g > 1e-10)) or (h.size and np.any(abs(h) > 1e-10)):
            raise ArithmeticError("Anchor outside original feasible domain")
        anchors = [certify(name, problem, i, x[i], f[i]) for i in range(8)]
        rows.append(
            dict(
                origin=origin,
                tie_order=order,
                anchor_x=x.tolist(),
                payoff=f.tolist(),
                anchors=anchors,
                distinct_anchors=distinct_anchors(f),
            )
        )
    selected = dict(select_original(rows, ideal, nadir))
    # This is the first spectral/geometric calculation in the preparation path.
    geo_start, geo_cpu = perf_counter(), process_time()
    selected["geometry"] = adaptive_geometry(selected["payoff"])
    geometry_cost = dict(
        cpu_seconds=process_time() - geo_cpu, wall_seconds=perf_counter() - geo_start
    )
    bound = (
        np.sqrt(2)
        if name in {"dtlz1", "dtlz2", "wfg4"}
        else 0.0
        if name in {"dtlz5", "wfg3", "maf13"}
        else 2 * np.tan(np.pi / 8)
        if name == "maf9"
        else selected["minimum_original_distance"]
    )
    evidence = {
        "dtlz1": "simplex diameter sqrt(2), attained by all eight vertices; face minimizers cannot exceed it",
        "dtlz2": "positive unit sphere diameter sqrt(2), attained by the eight axes",
        "wfg4": "scaled zero-distance positive sphere; efficiency forces distance zero; normalized diameter sqrt(2)",
        "dtlz5": "seven efficient individual optima necessarily coincide; primary optimum=0 over every admissible family",
        "wfg3": "seven individual zero minima force same efficient objective vector; primary optimum=0",
        "maf8": "unique individual minimizers; no alternative anchor decisions",
        "maf9": "on canonical Pareto-edge family, ||delta F_normalized||=2||delta x||/(2*cos(pi/8)); boundary perimeter/8 bounds nearest pair; vertices attain bound",
        "maf13": "five identical extra objectives have unique residual-zero global optimum; primary optimum=0; deterministic shape tie applied",
    }[name]
    return dict(
        policy=POLICY,
        problem=name,
        status="SELECTED" if selected["geometry"]["status"] == "VALID" else "BLOCKED",
        selected=selected,
        candidates=rows,
        normalization=dict(ideal=list(ideal), nadir=list(nadir)),
        selection_criteria=[
            "maximum_minimum_original_normalized_anchor_distance",
            "documented_deterministic_tie",
        ],
        tie_policy=TIE_POLICY,
        maximin_certificate=dict(
            upper_bound=float(bound),
            proof=evidence,
            scope="canonical certified Pareto-edge family"
            if name == "maf9"
            else "all globally efficient individual minima",
        ),
        costs=dict(
            ledger=ledger.summary(),
            cpu_seconds=process_time() - cpu,
            wall_seconds=perf_counter() - start,
            geometry=geometry_cost,
            optimizer_queries=0,
            indicator_queries=0,
            shared_allocation="once_per_benchmark_separate_not_amortized",
        ),
    )


def freeze(store, name, spec, preparation, reference):
    if preparation["status"] != "SELECTED":
        raise ValueError("Cannot freeze blocked geometry")
    stable = {
        k: preparation[k]
        for k in (
            "policy",
            "problem",
            "selected",
            "normalization",
            "selection_criteria",
            "tie_policy",
            "maximin_certificate",
        )
    }
    stable.update(
        schema=1,
        instance_identity=source_identity(spec),
        normalization_record_sha256=reference["record_sha256"],
    )
    record = dict(**stable, selection_id=fingerprint(stable), costs=preparation["costs"])
    record["record_sha256"] = fingerprint(record)
    directory = Path(store) / name
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / "active.json").exists():
        prior = load(store, name, spec)
        if prior["selection_id"] != record["selection_id"]:
            raise FileExistsError("Use a new immutable adaptive payoff registry")
        return prior
    atomic_json(directory / f"selected-{record['record_sha256']}.json", record)
    atomic_json(directory / "active.json", {"record_sha256": record["record_sha256"]})
    return load(store, name, spec)


def load(store, name, spec):
    directory = Path(store) / name
    digest = json.loads((directory / "active.json").read_text())["record_sha256"]
    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        raise ValueError("Malformed adaptive payoff pointer")
    record = json.loads((directory / f"selected-{digest}.json").read_text())
    if (
        record.get("record_sha256") != digest
        or fingerprint({k: v for k, v in record.items() if k != "record_sha256"}) != digest
    ):
        raise ValueError("Corrupt adaptive payoff")
    if (
        record["policy"] != POLICY
        or record["problem"] != name
        or name not in ACTIVE
        or record["instance_identity"] != source_identity(spec)
    ):
        raise ValueError("Adaptive payoff source, policy or instance differs")
    if record["selected"]["geometry"]["status"] != "VALID":
        raise ValueError("Adaptive geometry blocked")
    selected = record["selected"]
    payoff, x = np.asarray(selected["payoff"]), np.asarray(selected["anchor_x"])
    if (
        payoff.shape != (8, 8)
        or x.shape != (8, spec["n_variables"])
        or not np.isfinite(payoff).all()
        or not np.isfinite(x).all()
        or len(selected["anchors"]) != 8
        or not all(
            a["accepted"] and a["global_optimality"] and a["global_pareto_efficiency"]
            for a in selected["anchors"]
        )
    ):
        raise ValueError("Malformed or uncertified adaptive payoff")
    from .reference_store import load_reference

    reference, _ = load_reference(name, spec)
    if record["normalization_record_sha256"] != reference["record_sha256"] or record[
        "normalization"
    ] != {k: reference[k] for k in ("ideal", "nadir")}:
        raise ValueError("Adaptive fixed normalization differs from frozen benchmark reference")
    return record


def restore(record, problem, ledger):
    selected = record["selected"]
    x, p = np.asarray(selected["anchor_x"]), np.asarray(selected["payoff"])
    f, g, h = ledger.evaluate(problem, x, "frozen_payoff_verification")
    if (
        not np.allclose(f, p, atol=1e-10, rtol=1e-10)
        or (g.size and np.any(g > 1e-10))
        or (h.size and np.any(abs(h) > 1e-10))
    ):
        raise ArithmeticError("Adaptive anchor verification failed")
    anchors = [certify(record["problem"], problem, i, x[i], f[i]) for i in range(8)]
    if not all(c["accepted"] for c in anchors):
        raise ArithmeticError("Adaptive global certificate failed")
    spectrum = decompose(p)
    geometry = selected["geometry"]
    if spectrum.dimensions["ceil"] != geometry["dimension"]:
        raise ArithmeticError("Adaptive spectral dimension differs")
    points = np.asarray(geometry["projection"])
    groups = tuple(tuple(g) for g in geometry["groups"])
    if (
        points.shape != (8, geometry["dimension"])
        or not np.isfinite(points).all()
        or not np.allclose(points, spectrum.project(geometry["dimension"]), atol=1e-9, rtol=1e-9)
        or not groups
        or set().union(*map(set, groups)) != set(range(8))
        or not all(
            len(g) == geometry["dimension"] + 1 and full_dimensional(points[list(g)])
            for g in groups
        )
    ):
        raise ArithmeticError("Adaptive cover is malformed or degenerate")
    return x, p, spectrum, points, groups, tuple(geometry["overlaps"]), anchors
