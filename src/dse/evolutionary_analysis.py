"""Read-only global diagnostics of paid evolutionary histories; no model queries."""

import json
from itertools import combinations
from pathlib import Path
from time import perf_counter, process_time

import numpy as np

from .execution_budget import decision_key
from .metrics import indicators, nondominated, normalize
from .resources import peak_rss_bytes

ALGORITHMS = ("NSGA-II", "NSGA-III", "MOEA/D")
APPROXIMATE = {"dtlz5", "dtlz6", "wfg3", "maf6"}
MILESTONES = (1000, 5000, 10000, 25000, 50000)
METRIC_KEYS = ("igd_plus", "hypervolume", "spacing", "gain_entropy")


def proportional_prefixes(budget, allocations):
    """Largest remainder allocation, proportional to the original group quotas."""
    a = np.asarray(allocations, dtype=np.int64)
    if budget < 0 or a.ndim != 1 or not len(a) or np.any(a < 0) or not a.sum() or budget > a.sum():
        raise ValueError("Invalid proportional prefix budget/allocations")
    numerators = int(budget) * a
    counts, remainders = numerators // a.sum(), numerators % a.sum()
    order = sorted(range(len(a)), key=lambda i: (-int(remainders[i]), i))
    for i in order[:int(budget - counts.sum())]:
        counts[i] += 1
    assert counts.sum() == budget and np.all(counts <= a)
    return counts


def prefix_indices(groups, counts):
    indices = []
    for i, count in enumerate(counts):
        available = np.flatnonzero(groups == i)
        if len(available) < count:
            raise ValueError("A group stopped before its proportional milestone")
        indices.extend(available[:count])
    return np.asarray(indices, dtype=int)


def relative_gain(full, dse, *, minimize, atol=1e-10, rtol=1e-9):
    if full is None or dse is None:
        return dict(percent=None, classification="unavailable", baseline_zero=False)
    delta = (full - dse) if minimize else (dse - full)
    tolerance = atol + rtol * max(abs(full), abs(dse))
    classification = "improves" if delta > tolerance else "worsens" if delta < -tolerance else "ties"
    return dict(percent=100 * delta / abs(full) if full != 0 else 0. if dse == 0 else None,
                classification=classification, baseline_zero=full == 0)


def monotonic_violations(rows, atol=1e-10, rtol=1e-9):
    violations = []
    previous = None
    for row in rows:
        if not row.get("available", True):
            continue
        if previous is not None:
            for key, sign in (("igd_plus", 1), ("hypervolume", -1)):
                if row[key] is None or previous[key] is None:
                    continue
                excess = sign * (row[key] - previous[key])
                tolerance = atol + rtol * max(abs(row[key]), abs(previous[key]))
                if excess > tolerance:
                    violations.append(dict(metric=key, previous_budget=previous["budget"],
                                           budget=row["budget"], excess=excess, tolerance=tolerance))
        previous = row
    return violations


def geometric_context(record):
    g = record["selected"]["geometry"]
    groups = list(map(set, g["groups"]))
    jaccards = [len(a & b) / len(a | b) for a, b in combinations(groups, 2)]
    coverage = [sum(i in group for group in groups) for i in range(8)]
    return dict(spectral_dimension=g["dimension"], groups=len(groups),
                maximum_geometric_overlap=g["maximum_overlap"], minimum_projected_edge=g["minimum_edge"],
                mean_objective_jaccard=float(np.mean(jaccards)) if jaccards else 0.,
                maximum_objective_jaccard=max(jaccards, default=0.), objective_coverage_counts=coverage)


def analyze_run(output, reference_record, reference_path, payoff_record, *, milestones=MILESTONES, progress=None):
    """All feasibility and metric computations use stored F/G/H, never a model."""
    started = (perf_counter(), process_time())
    output = Path(output)
    result = json.loads((output / "result.json").read_text(encoding="utf-8"))
    if result["algorithm"] not in ALGORITHMS:
        raise ValueError("Only the three authorized evolutionary algorithms are diagnosed")
    with np.load(output / "history.npz", allow_pickle=False) as raw:
        x, f, g, h, group_ids = (raw[k].copy() for k in ("X", "F", "G", "H", "group"))
    assert len(x) == result["optimization_evaluations"] and f.shape == (len(x), 8)
    assert np.isfinite(f).all() and np.isfinite(x).all()
    assert len(g) == len(h) == len(group_ids) == len(x)
    assert sum(r["consumed"] for r in result["optimization_by_group"]) == len(x)
    for i, row in enumerate(result["optimization_by_group"]):
        assert int((group_ids == i).sum()) == row["consumed"]
    with np.load(output / "solutions.npz", allow_pickle=False) as raw:
        ax, af, ag, ah, a_nd_x, a_nd_f = (raw[k].copy() for k in ("X", "F", "G", "H", "nd_X", "nd_F"))
    with np.load(reference_path, allow_pickle=False) as raw:
        reference = raw["F"].copy()
    assert result["metric_reference_record"] == reference_record["record_sha256"]
    assert result["selected_payoff_record"] == payoff_record["record_sha256"]
    assert result["metric_normalization"] == {k: reference_record[k] for k in ("ideal", "nadir", "hv_reference_normalized")}
    expected_groups = payoff_record["selected"]["geometry"]["groups"] if result["condition"] == "DSE" else [list(range(8))]
    assert result["objective_groups"] == expected_groups
    feasible = ((g <= 1e-8).all(axis=1) & (np.abs(h) <= 1e-8).all(axis=1))
    expected_x, expected_f = nondominated(ax, af, ag, ah)
    np.testing.assert_array_equal(expected_x, a_nd_x)
    np.testing.assert_array_equal(expected_f, a_nd_f)
    b_nd_x, b_nd_f = nondominated(x, f, g, h)
    paid = {decision_key(row): fi for row, fi in zip(x, f, strict=True)}
    associations = [decision_key(row) in paid and np.array_equal(paid[decision_key(row)], fi)
                    for row, fi in zip(ax, af, strict=True)]
    ideal, nadir, hv_point = (reference_record[k] for k in ("ideal", "nadir", "hv_reference_normalized"))
    metric_seconds = dict(cpu_seconds=0., wall_seconds=0.)

    def measure(values, budget=None):
        if progress is not None:
            z = normalize(values, ideal, nadir)
            progress(dict(budget=budget, nondominated_count=len(values),
                          hv_contributing_points=int(np.all(z < hv_point, axis=1).sum()), status="computing_exact_metrics"))
        clock = (perf_counter(), process_time())
        value = indicators(values, reference, ideal, nadir, hv_point)
        cost = dict(wall_seconds=perf_counter() - clock[0], cpu_seconds=process_time() - clock[1])
        for key in cost:
            metric_seconds[key] += cost[key]
        return value, cost

    curves = []
    allocations = result["optimization_allocations"]
    b_metrics = None
    for budget in milestones:
        counts = proportional_prefixes(budget, allocations)
        try:
            ids = prefix_indices(group_ids, counts)
        except ValueError:
            curves.append(dict(budget=budget, available=False, reason="early termination in a group",
                               prefix_counts=counts.tolist()))
            continue
        _, nd_f = nondominated(x[ids], f[ids], g[ids], h[ids])
        metrics, cost = measure(nd_f, budget)
        curves.append(dict(budget=budget, available=True, evaluated_count=len(ids), prefix_counts=counts.tolist(),
                           nondominated_count=len(nd_f), metric_cpu_seconds=cost["cpu_seconds"],
                           metric_wall_seconds=cost["wall_seconds"], **metrics))
        if budget == len(x) == sum(allocations):
            b_metrics = metrics
    if b_metrics is None:
        b_metrics, _ = measure(b_nd_f)
    violations = monotonic_violations(curves)
    retained = {decision_key(row) for row in a_nd_x}
    b_keys = {decision_key(row) for row in b_nd_x}
    retention = len(retained & b_keys)
    # Equal objective vectors can have different decisions. Record both notions.
    a_objectives = {row.tobytes() for row in a_nd_f}
    b_objectives = {row.tobytes() for row in b_nd_f}
    comparison = dict(a_count=len(a_nd_f), b_count=len(b_nd_f), a_returned_count=len(ax),
        feasible_history_count=int(feasible.sum()), evaluated_history_count=len(x),
        a_decision_fitness_associations_correct=all(associations), a_missing_paid_vectors=len(associations) - sum(associations),
        b_decisions_retained_in_a=retention, b_decision_retention_fraction=retention / len(b_keys) if b_keys else None,
        b_objective_retention_fraction=len(a_objectives & b_objectives) / len(b_objectives) if b_objectives else None,
        a_hv_excluded_points=result["hv_excluded_points"], b_hv_excluded_points=b_metrics["hv_excluded_points"],
        analysis_model_queries=0, metric_cost=metric_seconds)
    for key in METRIC_KEYS:
        comparison[f"a_{key}"] = result[key]
        comparison[f"b_{key}"] = b_metrics[key]
    a_metrics = {k: result[k] for k in (*METRIC_KEYS, "hv_excluded_points")}
    # B contains every paid point used by A, subject to duplicate representatives.
    if all(associations) and len(a_nd_f):
        for key, minimize in (("igd_plus", True), ("hypervolume", False)):
            state = relative_gain(a_metrics[key], b_metrics[key], minimize=minimize)
            if state["classification"] == "worsens":
                violations.append(dict(metric=key, comparison="B must weakly improve over A", **state))
    extrema = []
    for label, values in (("A", a_nd_f), ("B", b_nd_f)):
        z = normalize(values, ideal, nadir)
        for j in range(8):
            extrema.append(dict(archive=label, objective=j, minimum=float(values[:, j].min()) if len(values) else None,
                                maximum=float(values[:, j].max()) if len(values) else None,
                                minimum_normalized=float(z[:, j].min()) if len(z) else None,
                                maximum_normalized=float(z[:, j].max()) if len(z) else None))
    returned_ids = np.repeat(np.arange(len(allocations)), [r["returned_decisions"] for r in result["optimization_by_group"]])
    assert len(returned_ids) == len(ax)
    normalized_all = normalize(f, ideal, nadir)
    baseline = normalized_all[feasible].min(axis=0) if feasible.any() else np.zeros(8)
    groups = []
    for i, row in enumerate(result["optimization_by_group"]):
        current = af[returned_ids == i]
        z = normalize(current, ideal, nadir)
        included = row["objectives"]
        omitted = sorted(set(range(8)) - set(included))
        groups.append(dict(group=i, objectives=included, omitted_objectives=omitted, allocated=row["allocated"],
            consumed=row["consumed"], unused=row["unused"], returned_count=len(current),
            included_regret_mean=float(np.mean(z[:, included] - baseline[included])) if len(z) else None,
            omitted_regret_mean=float(np.mean(z[:, omitted] - baseline[omitted])) if len(z) and omitted else None,
            global_nd_from_group_in_history=len({decision_key(point) for point in x[group_ids == i]} & b_keys),
            returned_normalized_min=np.min(z, axis=0).tolist() if len(z) else None,
            returned_normalized_mean=np.mean(z, axis=0).tolist() if len(z) else None))
    return dict(archive_comparison=comparison, convergence=curves, extrema=extrema, group_diagnostics=groups,
        violations=violations, geometry=geometric_context(payoff_record),
        reference_approximate=result["problem"] in APPROXIMATE,
        analysis_cpu_seconds=process_time() - started[1], analysis_wall_seconds=perf_counter() - started[0],
        diagnostic_peak_rss_bytes=peak_rss_bytes(), analysis_model_queries=0)
