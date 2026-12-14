"""Bounded deterministic families of certified individual minimizers.

Certificates are checked before geometry. A small numerical objective residual
alone never proves membership in the minimizer family. All model calls use Ledger.
"""

from dataclasses import asdict, dataclass
from time import perf_counter, process_time

import numpy as np

from ._legacy.turning import SIGN, quadratic_anchor
from .anchors import dtlz7_landmarks, dtlz7_q, maf13_link, wfg4_axis_decisions
from .checkpoint import fingerprint
from .problems import NAMES, anchor_decisions

POLICY = "geometric-payoff-selection-v2"
CRITERIA_ORDER = ("dimension", "maximum_overlap", "n_groups", "negative_minimum_edge")
HISTORICAL_POLICY = "analytic-pareto-witness-v1"


@dataclass(frozen=True)
class Settings:
    max_payoffs: int = 24
    max_candidates_per_objective: int = 8
    model_query_limit: int = 512
    generation_seed: int = 20261214
    optimality_atol: float = 1e-10
    optimality_rtol: float = 1e-10
    feasibility_atol: float = 1e-8
    box_atol: float = 1e-10
    encoding_atol: float = 2e-14
    overlap_equivalence_atol: float = 1e-8
    edge_round_decimals: int = 12

    def __post_init__(self):
        for key, low, high in (("max_payoffs", 1, 256), ("max_candidates_per_objective", 1, 32),
                               ("model_query_limit", 8, 5000), ("generation_seed", 0, 2**32 - 1)):
            value = getattr(self, key)
            if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                raise ValueError(f"Invalid {key}")
        # v2 retains the v1 fixed tolerances before any geometry is observed. Limits/seed can vary.
        fixed = {"optimality_atol": 1e-10, "optimality_rtol": 1e-10, "feasibility_atol": 1e-8,
                 "box_atol": 1e-10, "encoding_atol": 2e-14,
                 "overlap_equivalence_atol": 1e-8, "edge_round_decimals": 12}
        if any(getattr(self, k) != v for k, v in fixed.items()):
            raise ValueError("Policy v2 requires its documented fixed tolerances")


def quadratic_certificate(problem, objective, x, multiplier, settings):
    coeff = problem.coeff[:, objective] * SIGN[objective]
    matrix = np.diag(2 * coeff[4:7])
    rows, cols = np.triu_indices(3, 1)
    matrix[rows, cols] = matrix[cols, rows] = coeff[7:]
    values, vectors = np.linalg.eigh(matrix)
    shifted = values + multiplier
    scale = max(1., float(np.linalg.norm(matrix)), float(np.linalg.norm(coeff[1:4])))
    rhs = vectors.T @ coeff[1:4]
    positive = shifted > 1e-12 * scale
    null_residual = float(np.linalg.norm(rhs[~positive]))
    stationary = float(np.linalg.norm(matrix @ x + coeff[1:4] + multiplier * x))
    complementarity = float(abs(multiplier * (np.linalg.norm(x)**2 - problem.radius**2)))
    lower = float(coeff[0] - .5 * np.sum(rhs[positive]**2 / shifted[positive]) -
                  .5 * multiplier * problem.radius**2)
    valid = bool(multiplier >= 0 and shifted.min() >= 0 and null_residual <= 1e-10 * scale and
                 stationary <= 1e-8 * scale and complementarity <= 1e-8 * scale)
    return {"valid": valid, "reference": lower, "multiplier": float(multiplier),
            "minimum_shifted_eigenvalue": float(shifted.min()), "stationarity_residual": stationary,
            "complementarity_residual": complementarity, "nullspace_residual": null_residual,
            "certificate_scale": scale, "unique": bool(shifted.min() > 1e-10 * scale)}


def witness_membership(name, problem, objective, x, witness, canonical, settings):
    """Check the symbolic family, separately from the objective-value tolerance."""
    kind = witness["kind"]
    if name == "dtlz7":
        if kind == "dtlz7_zero_face" and objective < 7:
            return bool(x[objective] == 0.)
        if kind == "dtlz7_global" and objective == 7:
            peak = dtlz7_landmarks()[2]
            return bool(np.allclose(x[:7], peak, atol=settings.encoding_atol, rtol=0.) and np.all(x[7:] == 0.))
    if kind == "wfg4_axis" and name == "wfg4":
        axis, upper = witness.get("axis"), witness.get("upper")
        return bool(isinstance(axis, int) and not isinstance(axis, bool) and 0 <= axis < 8 and
                    axis != objective and isinstance(upper, bool) and
                    np.array_equal(x, wfg4_axis_decisions(problem, upper)[axis]))
    if kind == "maf6_endpoint" and name == "maf6":
        return bool(x[0] == (1. if objective < 7 else 0.))
    if kind == "maf9_line" and name == "maf9":
        a, b = problem.vertices[objective], problem.vertices[(objective + 1) % 8]
        expected = (a + b) / 2 + witness["parameter"] * (b - a)
        return bool(np.allclose(x, expected, atol=settings.encoding_atol * max(1., np.linalg.norm(expected)), rtol=0.))
    if kind == "maf13_link" and name == "maf13":
        a, b = witness["a"], witness["b"]
        shape_zero = (a == 0. if objective == 0 else (a == 1. or b == 0.) if objective == 1 else
                      (a == 1. or b == 1.) if objective == 2 else a == 0. and b == .5)
        return bool(shape_zero and np.allclose(x, maf13_link(a, b), atol=settings.encoding_atol, rtol=0.))
    if kind == "wfg3_unused" and name == "wfg3":
        width = problem.k // 7
        return bool(np.array_equal(x[:width], canonical[objective, :width]) and
                    np.array_equal(x[problem.k:], canonical[objective, problem.k:]))
    if kind == "dtlz2_axis" and name == "dtlz2":
        # Canonical row j is the g=0 unit-axis point e_((j+1) mod 8).
        # Nonnegativity proves f_i*=0 on every different axis, before evaluation.
        source = witness.get("canonical_row")
        return bool(isinstance(source, int) and not isinstance(source, bool) and 0 <= source < 8 and
                    (source + 1) % 8 != objective and np.array_equal(x, canonical[source]))
    if kind == "historical_nonnegative" and name in {"dtlz2", "dtlz5", "dtlz6", "maf8"}:
        return bool(np.array_equal(x, canonical[objective]))
    if kind == "quadratic_global" and name == "turning":
        return quadratic_certificate(problem, objective, x, witness["multiplier"], settings)["valid"]
    return False


def default_witness(name, problem, objective, x, diagnostic):
    if name == "dtlz7":
        return {"kind": "dtlz7_global" if objective == 7 else "dtlz7_zero_face"}
    if name == "wfg4":
        return {"kind": "wfg4_axis", "axis": (objective + 1) % 8, "upper": False}
    if name == "maf6":
        return {"kind": "maf6_endpoint"}
    if name == "maf9":
        return {"kind": "maf9_line", "parameter": 0.}
    if name == "maf13":
        return {"kind": "maf13_link", "a": float(x[0]), "b": float(x[1])}
    if name == "wfg3":
        return {"kind": "wfg3_unused"}
    if name == "turning":
        return {"kind": "quadratic_global", "multiplier": diagnostic["multiplier"]}
    return {"kind": "historical_nonnegative"}


def validate_candidate(name, problem, objective, x, witness, reference, canonical, settings, ledger,
                       *, origin, mixable=True):
    if name not in NAMES or not isinstance(objective, int) or not 0 <= objective < 8:
        raise ValueError("Invalid candidate instance/objective")
    x = np.asarray(x, dtype=float)
    encoded = x.tolist() if np.isfinite(x).all() else None
    identifier = fingerprint({"name": name, "objective": objective, "x": encoded, "witness": witness})
    record = {"id": identifier, "problem": name, "objective": objective, "x": encoded,
              "F": None, "reference": float(reference), "witness": witness, "origin": origin,
              "mixable": mixable, "accepted": False, "optimality_residual": None,
              "bound_residual": None, "inequality_residual": None, "equality_residual": None,
              "certification": "ANALYTICAL" if name != "turning" else "NUMERICAL_GLOBAL_CERTIFICATE",
              "tolerances": {k: v for k, v in asdict(settings).items() if "atol" in k or "rtol" in k}}
    if (x.shape != (problem.n_var,) or not np.isfinite(x).all() or
            np.any(x < problem.xl - settings.box_atol) or np.any(x > problem.xu + settings.box_atol)):
        record["reason"] = "invalid decision shape, bounds or nonfinite value"
        return record
    record["bound_residual"] = max(0., float(np.max(problem.xl - x)), float(np.max(x - problem.xu)))
    if not witness_membership(name, problem, objective, x, witness, canonical, settings):
        record["reason"] = "not a certified member of the individual minimizer family"
        return record
    f, g, h = ledger.evaluate(problem, x, "candidate_verification")
    optimality = abs(float(f[0, objective]) - reference)
    inequality = max(0., float(g.max())) if g.size else 0.
    equality = float(np.abs(h).max()) if h.size else 0.
    record.update(F=f[0].tolist(), optimality_residual=optimality,
                  inequality_residual=inequality, equality_residual=equality,
                  G=g[0].tolist(), H=h[0].tolist())
    record["accepted"] = bool(optimality <= settings.optimality_atol + settings.optimality_rtol * abs(reference) and
                              inequality <= settings.feasibility_atol and equality <= settings.feasibility_atol)
    record["reason"] = "certified family, feasible and attained reference" if record["accepted"] else "objective/constraint verification failed"
    if name == "turning":
        record["global_certificate"] = quadratic_certificate(problem, objective, x, witness["multiplier"], settings)
        record["global_certificate"]["duality_gap"] = float(f[0, objective] - reference)
    return record


def generate_candidates(name, problem, settings, ledger):
    if name not in NAMES or problem.n_obj != 8:
        raise ValueError("Only the eleven configured eight-objective instances are supported")
    before = ledger.evaluations
    started, cpu = perf_counter(), process_time()
    canonical, payoff, diagnostics = anchor_decisions(name, problem, ledger)
    canonical_times = {"cpu_seconds": process_time() - cpu, "wall_seconds": perf_counter() - started}
    # anchor_decisions charges its actual construction calls to the historical
    # payoff phase. Classify these exact calls as anchor search in this ledger.
    charged = ledger.evaluations - before
    ledger.phases["payoff"] -= charged
    if not ledger.phases["payoff"]:
        del ledger.phases["payoff"]
    ledger.phases["anchor_search"] = ledger.phases.get("anchor_search", 0) + charged
    for i in range(len(ledger.history) - charged, len(ledger.history)):
        row = ledger.history[i]
        ledger.history[i] = (*row[:4], "anchor_search")
    references = np.r_[np.zeros(3), np.full(5, 1 / 16)] if name == "maf13" else np.zeros(8)
    if name == "dtlz7":
        references[-1] = 16 - 7 * dtlz7_q(dtlz7_landmarks()[2])
    uniqueness = []
    if name == "turning":
        references = np.array([quadratic_certificate(problem, i, canonical[i], diagnostics[i]["multiplier"], settings)["reference"] for i in range(8)])
        uniqueness = [quadratic_certificate(problem, i, canonical[i], diagnostics[i]["multiplier"], settings) for i in range(8)]
    pools, templates = [[] for _ in range(8)], []
    truncated = 0

    def add_matrix(label, decisions, witnesses=None, mixable=True):
        nonlocal truncated
        choices = []
        for i, x in enumerate(decisions):
            prior = next((j for j, r in enumerate(pools[i]) if np.array_equal(r["x"], x)), None)
            if prior is None:
                if len(pools[i]) >= settings.max_candidates_per_objective:
                    truncated += 1
                    return
                witness = witnesses[i] if witnesses else default_witness(name, problem, i, x, diagnostics[i] if diagnostics else {})
                prior = len(pools[i])
                pools[i].append(validate_candidate(name, problem, i, x, witness, references[i], canonical,
                                settings, ledger, origin=label, mixable=mixable))
            choices.append(prior)
        templates.append({"label": label, "choices": choices})

    add_matrix("canonical", canonical)
    if name == "dtlz7":
        a, _, peak = dtlz7_landmarks()
        for label, value in (("shared_zero_faces", 0.), ("first_peak_faces", a),
                             ("midpoint_faces", .5), ("upper_faces", 1.)):
            x = canonical.copy()
            x[:7, :7] = value
            x[np.arange(7), np.arange(7)] = 0.
            add_matrix(label, x)
        x = canonical.copy()
        x[:7, :7] = np.where((np.arange(7)[:, None] + np.arange(7)) % 2, a, peak)
        x[np.arange(7), np.arange(7)] = 0.
        add_matrix("alternating_pareto_regions", x)
        x = canonical.copy()
        x[:7, 7:] = .5
        add_matrix("distance_ties", x)
    elif name == "wfg4":
        axes = wfg4_axis_decisions(problem)
        for k in range(2, 8):
            indices = [(i + 1) % k for i in range(8)]
            add_matrix(f"axis_recombination_k{k}", axes[indices],
                       [{"kind": "wfg4_axis", "axis": j, "upper": False} for j in indices])
        indices = [(i + 1) % 8 for i in range(8)]
        add_matrix("upper_endpoint_axis_encoding", wfg4_axis_decisions(problem, True)[indices],
                   [{"kind": "wfg4_axis", "axis": j, "upper": True} for j in indices])
    elif name == "dtlz2":
        # k=8 is canonical. k=2..7 use k distinct axes without placing e_i
        # on row i. Their true individual minima are certified, not projected.
        for k in range(2, 8):
            sources = [(((i + 1) % k) - 1) % 8 for i in range(8)]
            add_matrix(f"axis_recombination_k{k}", canonical[sources],
                       [{"kind": "dtlz2_axis", "canonical_row": j} for j in sources])
    elif name == "maf6":
        for label, step, offset in (("audited_distance_ties", .01, 0), ("small_distance_ties", 1e-6, 1),
                                    ("medium_distance_ties", 1e-4, 1), ("wide_distance_ties", .03, 1)):
            x = canonical.copy()
            x[:7, 7:] += (np.arange(7) + offset)[:, None] * step
            add_matrix(label, x)
        x = canonical.copy()
        x[:7, 7:] = 1.
        add_matrix("upper_distance_extreme", x)
    elif name == "maf9":
        edge = np.roll(problem.vertices, -1, axis=0) - problem.vertices
        def line_matrix(label, parameters, mixable=True):
            x = canonical + np.asarray(parameters)[:, None] * edge
            add_matrix(label, x, [{"kind": "maf9_line", "parameter": float(t)} for t in parameters], mixable)
        line_matrix("left_vertices", np.full(8, -.5))
        line_matrix("audited_alternating_vertices", np.where(np.arange(8) % 2, .5, -.5))
        line_matrix("right_vertices", np.full(8, .5))
        line_matrix("quarter_positive", np.full(8, .25))
        line_matrix("quarter_negative", np.full(8, -.25))
        line_matrix("audited_far_lines", 100 / np.linalg.norm(edge, axis=1), False)
        line_matrix("shifted_origin_projection", (edge @ np.array([.1, .2])) / np.sum(edge**2, axis=1))
    elif name == "maf13":
        def linked(label, shapes):
            x = canonical.copy()
            for i, (a, b) in enumerate(shapes):
                x[i] = maf13_link(a, b)
            add_matrix(label, x)
        linked("audited_endpoint_ties", [(0., 0.), (1., .5), (0., 1.)])
        linked("audited_interior_ties", [(0., .25), (.25, 0.), (.25, 1.)])
        linked("shared_pole_minima", [(0., .5), (1., .5), (1., .5)])
        for parameter in (0., .25, .5, .75, 1.):
            linked(f"linked_grid_{parameter}", [(0., parameter), (parameter, 0.), (parameter, 1.)])
    elif name == "wfg3":
        width = problem.k // 7
        for parameter in (0., .25, .75, 1.):
            x = canonical.copy()
            x[:, width:problem.k] = problem.xu[width:problem.k] * parameter
            add_matrix(f"unused_positions_{parameter}", x)
    elif name == "turning":
        for i, diag in enumerate(diagnostics):
            if diag["multiple"]:
                ledger.solver_calls += 1
                alternate, multiplier, _, _ = quadratic_anchor(problem.coeff[:, i] * SIGN[i], problem.radius, -1)
                x = canonical.copy()
                x[i] = alternate
                witnesses = [default_witness(name, problem, j, row, diagnostics[j]) for j, row in enumerate(x)]
                witnesses[i]["multiplier"] = multiplier
                add_matrix(f"verified_hard_case_objective_{i}", x, witnesses)
    return {"pools": pools, "templates": templates, "canonical_x": canonical.tolist(),
            "canonical_payoff": payoff.tolist(), "reference": references.tolist(),
            "canonical_times": canonical_times,
            "truncated_proposals": truncated, "turning_uniqueness": uniqueness}
