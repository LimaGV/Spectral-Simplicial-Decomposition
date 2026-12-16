"""Read-only pilot checks and synchronized IGD+ history diagnostics.

No model call, payoff selection or exact history hypervolume is made here.
"""

import json
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
from moocore import igd_plus

from .execution_budget import decision_key, split_budget
from .evolutionary_analysis import (
    geometric_context,
    proportional_prefixes,
    prefix_indices,
    relative_gain,
)
from .metrics import nondominated, normalize, spacing, gain_entropy
from .resources import peak_rss_bytes

ALGORITHMS = ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA")
PILOTS = ("dtlz5", "wfg3", "maf8", "maf9", "maf13")
MILESTONES = (1000, 5000, 10000, 25000, 50000)


def read_arrays(output):
    output = Path(output)
    with np.load(output / "history.npz", allow_pickle=False) as data:
        history = {k: data[k].copy() for k in ("X", "F", "G", "H", "phase", "group")}
    with np.load(output / "solutions.npz", allow_pickle=False) as data:
        final = {k: data[k].copy() for k in ("X", "F", "G", "H", "nd_X", "nd_F")}
    return history, final


def audit_output(output, result, spec, payoff):
    history, final = read_arrays(output)
    x, f, g, h = (history[k] for k in ("X", "F", "G", "H"))
    assert len(x) == result["optimization_evaluations"] == result["optimization_budget"]
    assert f.shape == (len(x), 8) and all(
        np.isfinite(history[k]).all() for k in ("X", "F", "G", "H")
    )
    assert np.all(x >= np.asarray(spec["lower_bounds"]) - 1e-10) and np.all(
        x <= np.asarray(spec["upper_bounds"]) + 1e-10
    )
    assert (g <= 1e-8).all() and (abs(h) <= 1e-8).all()
    expected = (
        payoff["selected"]["geometry"]["groups"]
        if result["condition"] == "DSC"
        else [list(range(8))]
    )
    assert result["objective_groups"] == expected
    assert result["optimization_allocations"] == split_budget(
        result["optimization_budget"], len(expected)
    )
    assert result["shared_preparation"] == payoff["costs"]
    assert result["selected_payoff_record"] == payoff["record_sha256"]
    paid = {decision_key(xi): (fi, gi, hi) for xi, fi, gi, hi in zip(x, f, g, h, strict=True)}
    for xi, fi, gi, hi in zip(*(final[k] for k in ("X", "F", "G", "H")), strict=True):
        assert decision_key(xi) in paid
        for a, b in zip(paid[decision_key(xi)], (fi, gi, hi), strict=True):
            np.testing.assert_array_equal(a, b)
    nx, nf = nondominated(*(final[k] for k in ("X", "F", "G", "H")))
    np.testing.assert_array_equal(nx, final["nd_X"])
    np.testing.assert_array_equal(nf, final["nd_F"])
    assert len(final["X"]) == sum(r["returned_decisions"] for r in result["optimization_by_group"])
    for i, row in enumerate(result["optimization_by_group"]):
        assert row["consumed"] == row["allocated"] == int(np.count_nonzero(history["group"] == i))
    return dict(
        domain_valid=True,
        all_evaluations_feasible=True,
        decision_response_associations_correct=True,
        final_global_filter_correct=True,
        history_vectors=len(x),
        final_returned=len(final["X"]),
        final_global_nd=len(nf),
        allocations=result["optimization_allocations"],
        optimization_queries=result["optimization_evaluations"],
        physical_queries=result["physical_evaluations_this_run"],
        additional_output_reevaluations=result["additional_output_reevaluations"],
    )


def diagnose_igd(output, reference_record, reference_path, payoff):
    start, cpu = perf_counter(), process_time()
    output = Path(output)
    result = json.loads((output / "result.json").read_text())
    history, final = read_arrays(output)
    with np.load(reference_path, allow_pickle=False) as data:
        reference = data["F"].copy()
    ideal, nadir = (reference_record[k] for k in ("ideal", "nadir"))
    target = normalize(reference, ideal, nadir)
    assert result["metric_reference_record"] == reference_record["record_sha256"]
    x, f, g, h = (history[k] for k in ("X", "F", "G", "H"))
    rows = []
    previous = None
    violations = []
    bx, bf = None, None
    for budget in MILESTONES:
        counts = proportional_prefixes(budget, result["optimization_allocations"])
        clock, ct = perf_counter(), process_time()
        try:
            ids = prefix_indices(history["group"], counts)
        except ValueError as exc:
            rows.append(
                dict(
                    budget=budget,
                    available=False,
                    igd_plus=None,
                    reason=str(exc),
                    prefix_counts=counts.tolist(),
                )
            )
            continue
        bx, bf = nondominated(x[ids], f[ids], g[ids], h[ids])
        value = float(igd_plus(normalize(bf, ideal, nadir), ref=target)) if len(bf) else None
        rows.append(
            dict(
                budget=budget,
                available=value is not None,
                igd_plus=value,
                evaluated_count=len(ids),
                nondominated_count=len(bf),
                prefix_counts=counts.tolist(),
                cpu_seconds=process_time() - ct,
                wall_seconds=perf_counter() - clock,
            )
        )
        if (
            value is not None
            and previous is not None
            and value > previous + 1e-10 + 1e-9 * max(abs(previous), abs(value))
        ):
            violations.append(
                dict(metric="igd_plus", budget=budget, previous=previous, current=value)
            )
        if value is not None:
            previous = value
    if bx is None or len(x) != 50000:
        bx, bf = nondominated(x, f, g, h)
    keys = {decision_key(row) for row in bx}
    af, ax = final["nd_F"], final["nd_X"]
    retained = len(keys & {decision_key(row) for row in ax})
    objectives = {row.tobytes() for row in bf}
    comparison = dict(
        a_count=len(af),
        a_returned_count=len(final["X"]),
        b_count=len(bf),
        a_igd_plus=result["igd_plus"],
        b_igd_plus=previous,
        a_hypervolume=result["hypervolume"],
        b_hypervolume=None,
        b_hv_status="pending_separate_exact_diagnostic",
        history_model_queries=0,
        b_decisions_retained_in_a=retained,
        b_decision_retention_fraction=retained / len(keys) if keys else None,
        b_objective_retention_fraction=len(objectives & {r.tobytes() for r in af}) / len(objectives)
        if objectives
        else None,
        b_spacing=spacing(normalize(bf, ideal, nadir)) if len(bf) else None,
        b_gain_entropy=float(np.mean(gain_entropy(bf, ideal, nadir))) if len(bf) else None,
    )
    if relative_gain(result["igd_plus"], previous, minimize=True)["classification"] == "worsens":
        violations.append(
            dict(metric="igd_plus", comparison="history B must weakly improve final archive A")
        )
    feasible = (g <= 1e-8).all(axis=1) & (abs(h) <= 1e-8).all(axis=1)
    baseline = normalize(f[feasible], ideal, nadir).min(axis=0)
    returned_ids = np.repeat(
        np.arange(len(result["optimization_by_group"])),
        [r["returned_decisions"] for r in result["optimization_by_group"]],
    )
    groups = []
    for i, group in enumerate(result["optimization_by_group"]):
        values = normalize(final["F"][returned_ids == i], ideal, nadir)
        omitted = sorted(set(range(8)) - set(group["objectives"]))
        groups.append(
            dict(
                group=i,
                objectives=group["objectives"],
                omitted_objectives=omitted,
                returned_count=len(values),
                allocated=group["allocated"],
                consumed=group["consumed"],
                included_regret_mean=float(
                    np.mean(values[:, group["objectives"]] - baseline[group["objectives"]])
                )
                if len(values)
                else None,
                omitted_regret_mean=float(np.mean(values[:, omitted] - baseline[omitted]))
                if len(values) and omitted
                else None,
                returned_normalized_min=values.min(axis=0).tolist() if len(values) else None,
                returned_normalized_mean=values.mean(axis=0).tolist() if len(values) else None,
            )
        )
    extrema = []
    for label, values in (("A", af), ("B", bf)):
        z = normalize(values, ideal, nadir)
        for j in range(8):
            extrema.append(
                dict(
                    archive=label,
                    objective=j,
                    minimum=float(values[:, j].min()) if len(values) else None,
                    maximum=float(values[:, j].max()) if len(values) else None,
                    minimum_normalized=float(z[:, j].min()) if len(z) else None,
                    maximum_normalized=float(z[:, j].max()) if len(z) else None,
                )
            )
    return dict(
        convergence=rows,
        archive_comparison=comparison,
        groups=groups,
        extrema=extrema,
        history_archive_x=bx,
        history_archive_f=bf,
        geometry=geometric_context(payoff),
        violations=violations,
        reference_approximate=result["problem"] in {"dtlz5", "wfg3"},
        analysis_model_queries=0,
        analysis_cpu_seconds=process_time() - cpu,
        analysis_wall_seconds=perf_counter() - start,
        analysis_peak_rss_bytes=peak_rss_bytes(),
    )
