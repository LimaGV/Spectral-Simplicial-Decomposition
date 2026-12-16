"""Small infrastructure runs with explicit campaign gates and resumable trajectories."""

import argparse
import json
import multiprocessing
import os
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import yaml

from .adaptive_dsc import POLICY as ADAPTIVE_POLICY, DEFAULT_STORE as ADAPTIVE_STORE, ALGORITHMS as ADAPTIVE_ALGORITHMS, load as load_adaptive, restore as restore_adaptive
from .execution_budget import BUDGET_POLICY, ExecutionAccounting, StageTimes, split_budget
from .checkpoint import atomic_json, fingerprint, load, save
from .environment import ROOT, capture, code_hash
from .geometry import select_cover
from .metrics import indicators, nondominated
from .mola import MOLA, DEFAULT_SOURCE, provenance as mola_provenance
from .resources import peak_rss_bytes
from .reference_store import DEFAULT_REFERENCE_STORE, load_reference
from .nbi import chim, solve
from .optimizers import evolve, make_optimizer
from .payoff_candidates import HISTORICAL_POLICY, POLICY
from .payoff_store import DEFAULT_STORE, load_selected, restore_for_run
from .problems import NAMES, anchor_decisions, make_problem
from .spectral import decompose
from .coverage_pilot import validate_configuration as validate_coverage_configuration, load_design as load_coverage_design, bind as bind_coverage_design


def read_config(path, overrides=None):
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    config.update({k: v for k, v in (overrides or {}).items() if v is not None})
    if config.get("schema") != 1 or config.get("condition") not in {"Full", "DSE", "DSC"}:
        raise ValueError("Invalid schema or condition")
    if config.get("algorithm") not in {"NSGA-II", "NSGA-III", "MOEA/D", "NBI", "MOLA"}:
        raise ValueError("Unvalidated or unknown algorithm")
    if not isinstance(config.get("seed"), int) or config["seed"] < 0:
        raise ValueError("A nonnegative integer seed is required")
    if not isinstance(config.get("budget"), int) or config["budget"] <= 0:
        raise ValueError("A positive integer budget is required")
    if config.get("mode") not in {"smoke", "pilot", "campaign"}:
        raise ValueError("Explicit smoke, pilot or campaign mode required")
    if config["mode"] == "pilot" and config["algorithm"] not in {"NSGA-II", "NSGA-III", "MOEA/D", "MOLA"}:
        raise ValueError("Pilot mode allows only the three evolutionary algorithms or conditional MOLA")
    if config["mode"] == "smoke" and config["budget"] > 1000:
        raise ValueError("Smoke budget is capped at 1000 complete-vector queries")
    spec_path = ROOT / "configs/problems" / f'{config["problem"]}.yaml'
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    if spec["name"] != config["problem"]:
        raise ValueError("Problem metadata mismatch")
    config.setdefault("checkpoint_interval_evaluations", 1)
    interval = config["checkpoint_interval_evaluations"]
    if not isinstance(interval, int) or isinstance(interval, bool) or interval < 1:
        raise ValueError("Positive integer checkpoint interval required")
    config.setdefault("budget_policy", BUDGET_POLICY)
    if config["budget_policy"] != BUDGET_POLICY or config["budget"] > 50000:
        raise ValueError("Invalid optimization budget policy or limit above 50000")
    config.setdefault("payoff_policy", POLICY if config["condition"] == "DSE" else ADAPTIVE_POLICY)
    if config["payoff_policy"] not in {HISTORICAL_POLICY, POLICY, ADAPTIVE_POLICY}:
        raise ValueError("Unknown payoff policy")
    if config["payoff_policy"] == POLICY:
        config.setdefault("payoff_store", DEFAULT_STORE)
    if config["payoff_policy"] == ADAPTIVE_POLICY:
        config.setdefault("payoff_store", ADAPTIVE_STORE)
        allowed = (*ADAPTIVE_ALGORITHMS, "MOLA") if config["mode"] == "pilot" else ADAPTIVE_ALGORITHMS
        if config["algorithm"] not in allowed or config["condition"] not in {"Full", "DSC"}:
            raise ValueError("Adaptive DSC allows only the three active algorithms and Full/DSC")
        if config["algorithm"] == "MOLA":
            fixed = {"refinement": .4, "grids": 30, "archive_size": 100, "checkpoint_interval": 1000}
            config.setdefault("mola_parameters", fixed.copy())
            if config.get("population") != 48 or config["mola_parameters"] != fixed:
                raise ValueError("Adaptive MOLA pilot requires fixed validated parameters and population 48")
    elif config["condition"] == "DSC":
        raise ValueError("DSC requires the adaptive payoff policy")
    active = yaml.safe_load((ROOT / "configs/benchmarks.yaml").read_text())["instances"]
    if config["problem"] not in active:
        raise ValueError("Problem is temporarily inactive in the current study")
    config.setdefault("metric_reference_store", DEFAULT_REFERENCE_STORE)
    validate_coverage_configuration(config)
    return config, spec


def campaign_gate(config, allow_campaign=False):
    if config["mode"] != "campaign":
        return
    if config.get("algorithm") in {"MOLA", "NBI"}:
        raise RuntimeError("MOLA and NBI are inactive in the current final campaign")
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    readiness = json.loads((ROOT / "configs/readiness.json").read_text())
    if config.get("budget_policy", BUDGET_POLICY) != protocol.get("budget_policy", BUDGET_POLICY):
        raise RuntimeError("Final campaign disabled: optimization budget policy differs")
    if config.get("payoff_policy") != protocol.get("payoff_policy", HISTORICAL_POLICY):
        raise RuntimeError("Final campaign disabled: payoff policy differs from the frozen study protocol")
    if not allow_campaign or not protocol["campaign_enabled"] or not readiness["ready"]:
        raise RuntimeError("Final campaign disabled: " + "; ".join(readiness["blockers"]))
    if config["budget"] != 50000 or config["seed"] not in protocol["new_seeds"]:
        raise ValueError("Campaign requires 50000 queries and an approved fresh seed")


def _last_evaluations(ledger, x):
    records = {np.asarray(row[0], dtype="<f8").tobytes(): row[1:4] for row in ledger.history}
    data = [records[np.asarray(xi, dtype="<f8").tobytes()] for xi in x]
    return tuple(np.asarray([row[i] for row in data]) for i in range(3))


def run(config_path, output, *, resume=False, allow_campaign=False, stop_after=None, overrides=None):
    entry = (perf_counter(), process_time())
    config, spec = read_config(config_path, overrides)
    campaign_gate(config, allow_campaign)
    output = Path(output).resolve()
    if config["mode"] != "campaign" and "final" in {p.lower() for p in output.parts}:
        raise ValueError("Smoke results cannot be written into a final directory")
    provenance = capture()
    frozen, frozen_load_wall, frozen_load_cpu = None, 0., 0.
    if config["payoff_policy"] in {POLICY, ADAPTIVE_POLICY}:
        started = (perf_counter(), process_time())
        store = Path(config["payoff_store"])
        loader = load_adaptive if config["payoff_policy"] == ADAPTIVE_POLICY else load_selected
        frozen = loader(store if store.is_absolute() else ROOT / store, config["problem"], spec)
        frozen_load_wall, frozen_load_cpu = perf_counter() - started[0], process_time() - started[1]
    metric_reference, reference_path = None, None
    if config.get("compute_metrics", True):
        metric_reference, reference_path = load_reference(config["problem"], spec, config["metric_reference_store"])
    import hashlib
    reference_sha = hashlib.sha256(reference_path.read_bytes()).hexdigest() if reference_path else None
    coverage_design_record = load_coverage_design(config, frozen)
    mola_origin = mola_provenance(config.get("mola_source", DEFAULT_SOURCE)) if config["algorithm"] == "MOLA" else None
    identity = fingerprint({"mola_author": mola_origin, "config": config, "spec": spec, "code": code_hash(),
        "packages": provenance["all_packages"], "python": provenance["python"],
        "reference_sha256": reference_sha,
        "metric_reference_record": metric_reference["record_sha256"] if metric_reference else None,
        "selected_payoff": frozen["record_sha256"] if frozen else None,
        "budget_policy": BUDGET_POLICY})
    if (output / "result.json").exists():
        result = json.loads((output / "result.json").read_text())
        if resume and result["identity"] == identity:
            return result
        raise FileExistsError("A completed result already exists; choose a new output")
    if output.exists() and any(output.iterdir()) and not resume:
        raise FileExistsError("Nonempty output requires explicit --resume")
    output.mkdir(parents=True, exist_ok=True)
    lock = output / "RUNNING.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError("Run is locked. Inspect the recorded PID before recovering a stale lock.") from None
    with os.fdopen(descriptor, "w") as stream:
        stream.write(json.dumps({"pid": os.getpid(), "identity": identity}))
    prelude = (perf_counter() - entry[0], process_time() - entry[1])
    state, optimization_clock, unsafe_receipt = None, None, None
    last_checkpoint_sha, last_checkpoint_physical = None, None

    def flush_optimization():
        nonlocal optimization_clock
        if optimization_clock is not None:
            state["timings"].elapsed("optimization", optimization_clock)
            optimization_clock = None

    def checkpoint(optimizer=None):
        nonlocal optimization_clock, last_checkpoint_sha, last_checkpoint_physical
        if optimizer is not None:
            state["optimizer"] = optimizer
            due_to_stop = stop_after is not None and state["ledger"].evaluations >= stop_after
            progress = state["accounting"].summary()["physical_evaluations_this_run"] - (last_checkpoint_physical or 0)
            if not due_to_stop and progress < config["checkpoint_interval_evaluations"]:
                return
        was_optimizing = optimization_clock is not None
        flush_optimization()
        if optimizer is not None:
            state["optimizer"] = optimizer
        started = (perf_counter(), process_time())
        snapshot = dict(state)
        snapshot["wall_accumulated"] += perf_counter() - entry[0]
        snapshot["cpu_accumulated"] += process_time() - entry[1]
        save(output, identity, snapshot)
        meta = json.loads((output / "checkpoint.json").read_text())
        last_checkpoint_sha = meta["sha256"]
        last_checkpoint_physical = state["accounting"].summary()["physical_evaluations_this_run"]
        state["timings"].elapsed("checkpoint_io", started)
        if stop_after is not None and state["ledger"].evaluations >= stop_after:
            raise InterruptedError("Intentional infrastructure checkpoint interruption")
        if was_optimizing:
            optimization_clock = (perf_counter(), process_time())

    try:
        if resume and (output / "checkpoint.json").exists():
            started = (perf_counter(), process_time())
            state = load(output, identity)
            meta = json.loads((output / "checkpoint.json").read_text())
            last_checkpoint_sha = meta["sha256"]
            last_checkpoint_physical = state["accounting"].summary()["physical_evaluations_this_run"]
            receipt_path = output / "timing_receipt.json"
            if receipt_path.exists():
                receipt = json.loads(receipt_path.read_text())
                if receipt["checkpoint_sha256"] == last_checkpoint_sha:
                    if not receipt["resume_safe"]:
                        unsafe_receipt = receipt
                        raise RuntimeError("Physical queries advanced beyond the saved checkpoint; refusing an unaccounted rollback")
                    state["timings"].values = receipt["timings"]
                    state["wall_accumulated"] = receipt["wall_time"]
                    state["cpu_accumulated"] = receipt["cpu_time"]
            state["timings"].add("preparation_specific", *prelude)
            state["timings"].elapsed("preparation_specific", started)
            state["frozen_load_wall_total"] += frozen_load_wall
            state["frozen_load_cpu_total"] += frozen_load_cpu
        else:
            if resume and (output / "error.json").exists():
                raise RuntimeError("No durable checkpoint exists for this failed attempt; refusing an unaccounted restart")
            accounting, timings = ExecutionAccounting(config["budget"]), StageTimes()
            timings.add("preparation_specific", *prelude)
            state = {"accounting": accounting, "ledger": accounting.optimization, "timings": timings,
                     "wall_accumulated": 0., "cpu_accumulated": 0.,
                     "frozen_load_wall_total": frozen_load_wall, "frozen_load_cpu_total": frozen_load_cpu}
            started = (perf_counter(), process_time())
            problem = make_problem(spec)
            ax, payoff, diagnostics, spectrum, points = None, None, [], None, None
            groups, fractions = (tuple(range(8)),), ()
            needs_payoff = frozen is not None or config["condition"] in {"DSE", "DSC"} or config["algorithm"] == "NBI"
            anchor_wall, anchor_cpu, spectral_wall, spectral_cpu = 0., 0., 0., 0.
            if needs_payoff:
                if frozen is not None:
                    verify_start = (perf_counter(), process_time())
                    ax, payoff, frozen_spectrum, frozen_points, frozen_groups, frozen_fractions, diagnostics = (restore_adaptive if config["payoff_policy"] == ADAPTIVE_POLICY else restore_for_run)(frozen, problem, accounting.verification)
                    restored = (perf_counter(), process_time())
                    model_end = accounting.verification.last_evaluation_end
                    anchor_wall, anchor_cpu = model_end[0] - verify_start[0], model_end[1] - verify_start[1]
                    spectral_wall, spectral_cpu = restored[0] - model_end[0], restored[1] - model_end[1]
                    if config["condition"] in {"DSE", "DSC"}:
                        spectrum, points, groups, fractions = frozen_spectrum, frozen_points, frozen_groups, frozen_fractions
                        if coverage_design_record is not None:
                            groups, fractions = bind_coverage_design(coverage_design_record, frozen, points)
                else:
                    ax, payoff, diagnostics = anchor_decisions(config["problem"], problem, accounting.preparation)
                if config["condition"] in {"DSE", "DSC"} and frozen is None:
                    spectral_start = (perf_counter(), process_time())
                    spectrum = decompose(payoff)
                    if not spectrum.rank:
                        raise ValueError("Zero-rank payoff: no DSE decomposition can be selected")
                    points = spectrum.project(spectrum.dimensions["ceil"])
                    groups, fractions = select_cover(points)
                    if not groups:
                        raise ValueError("No full objective cover exists")
                    spectral_wall, spectral_cpu = perf_counter() - spectral_start[0], process_time() - spectral_start[1]
            accounting.seed_optimization_cache(problem)
            state.update(problem=problem, groups=groups, fractions=fractions, anchor_x=ax, payoff=payoff,
                         spectrum=spectrum, points=points, diagnostics=diagnostics,
                         allocations=split_budget(config["budget"], len(groups)), group=0, optimizer=None,
                         decisions=[], solver_status=[], nbi_beta=0, current_group_start=None,
                         per_group_optimization=[], mola_diagnostics=[], shared_preparation=frozen["costs"] if frozen else None)
            if needs_payoff:
                np.savez_compressed(output / "decomposition.npz", anchor_x=ax, payoff=payoff,
                    normalized=spectrum.normalized if spectrum else np.empty(0),
                    basis=spectrum.basis if spectrum else np.empty(0),
                    singular=spectrum.singular if spectrum else np.empty(0), energy=spectrum.energy if spectrum else np.empty(0),
                    points=points if points is not None else np.empty(0))
            atomic_json(output / "config.json", {"run": config, "instance": spec, "environment": provenance, "identity": identity})
            atomic_json(output / "geometry.json", {"groups": [list(g) for g in groups], "pair_overlap_fractions": list(fractions),
                "anchor_diagnostics": diagnostics, "zero_based_labels": True,
                "effective_rank": spectrum.effective_rank if spectrum else None,
                "dimension": spectrum.dimensions["ceil"] if spectrum else None,
                "numerical_rank": spectrum.rank if spectrum else None,
                "singular_values": spectrum.singular.tolist() if spectrum else None,
                "payoff_policy": config["payoff_policy"], "budget_policy": BUDGET_POLICY,
                "selected_payoff_id": frozen["selection_id"] if frozen else None,
                "selected_payoff_record": frozen["record_sha256"] if frozen else None})
            timings.add("anchor_verification", anchor_wall, anchor_cpu)
            timings.add("spectral_simplicial", spectral_wall, spectral_cpu)
            timings.add("preparation_specific", perf_counter() - started[0] - anchor_wall - spectral_wall,
                        process_time() - started[1] - anchor_cpu - spectral_cpu)

        accounting, ledger, timings = state["accounting"], state["ledger"], state["timings"]
        checkpoint()
        while state["group"] < len(state["groups"]):
            i, group = state["group"], state["groups"][state["group"]]
            if state["current_group_start"] is None:
                state["current_group_start"] = ledger.summary()
            first = state["current_group_start"]
            ledger.ceiling = first["evaluations"] + state["allocations"][i]
            if config["algorithm"] == "NBI":
                if "nbi_betas" not in state:
                    started = (perf_counter(), process_time())
                    from pymoo.util.ref_dirs import get_reference_directions
                    state["nbi_betas"] = get_reference_directions("das-dennis", len(group), n_partitions=config.get("nbi_partitions", 1))
                    try:
                        state["nbi_chim"] = chim(state["payoff"][np.ix_(group, group)])
                        state["nbi_chim_error"] = None
                    except ValueError as error:
                        state["nbi_chim"], state["nbi_chim_error"] = None, str(error)
                    timings.elapsed("preparation_specific", started)
                for b in range(state["nbi_beta"], len(state["nbi_betas"])):
                    if state["nbi_chim_error"] is not None:
                        decision, status = None, {"status": "degenerate_chim", "message": state["nbi_chim_error"]}
                    else:
                        optimization_clock = (perf_counter(), process_time())
                        try:
                            decision, status = solve(state["problem"], group, state["anchor_x"], state["payoff"],
                                state["nbi_betas"][b], ledger, maxiter=config.get("nbi_maxiter", 100), prepared_chim=state["nbi_chim"])
                        finally:
                            flush_optimization()
                    state["solver_status"].append(dict(group=i, beta=b, **status))
                    if decision is not None:
                        state["decisions"].append(np.atleast_2d(decision))
                    state["nbi_beta"] = b + 1
                    checkpoint()
                reason = "degenerate_chim" if state["nbi_chim_error"] else "nbi_subproblems_completed"
            else:
                if state["optimizer"] is None:
                    started = (perf_counter(), process_time())
                    if config["algorithm"] == "MOLA":
                        state["optimizer"] = MOLA(state["problem"], group, ledger, config["population"], config["seed"] + i,
                            source=config.get("mola_source", DEFAULT_SOURCE), **config.get("mola_parameters", {}))
                    else:
                        state["optimizer"] = make_optimizer(config["algorithm"], state["problem"], group, ledger,
                                                            config["population"], config["seed"] + i)
                    timings.elapsed("preparation_specific", started)
                if config["algorithm"] == "MOLA":
                    started = (perf_counter(), process_time())
                    state["optimizer"].prepare()
                    timings.elapsed("preparation_specific", started)
                optimization_clock = (perf_counter(), process_time())
                try:
                    if config["algorithm"] == "MOLA":
                        decisions = state["optimizer"].evolve(state["allocations"][i], checkpoint)
                    else:
                        decisions = evolve(state["optimizer"], state["allocations"][i], checkpoint)
                finally:
                    flush_optimization()
                if len(decisions):
                    state["decisions"].append(decisions)
                reason = getattr(state["optimizer"], "budget_stop_reason", "allocation_completed")
                state["solver_status"].append({"group": i, "status": reason})
            if config["algorithm"] == "MOLA":
                state["mola_diagnostics"].append(dict(group=i, **state["optimizer"].diagnostics()))
            used = ledger.evaluations - first["evaluations"]
            state["per_group_optimization"].append({"group": i, "objectives": list(group),
                "returned_decisions": len(decisions) if config["algorithm"] != "NBI" else None,
                "allocated": state["allocations"][i], "consumed": used, "unused": state["allocations"][i] - used,
                "solver_calls": ledger.solver_calls - first["solver_calls"],
                "gradient_or_jacobian_callbacks": ledger.gradients - first["gradients"],
                "jacobians": ledger.jacobians - first["jacobians"], "cache_hits": ledger.cache_hits - first["cache_hits"],
                "status": reason})
            state["optimizer"], state["current_group_start"], ledger.ceiling = None, None, None
            state["group"] += 1
            state["nbi_beta"] = 0
            for key in ("nbi_betas", "nbi_chim", "nbi_chim_error"):
                state.pop(key, None)
            checkpoint()
        ledger.closed = True
        checkpoint()
        started = (perf_counter(), process_time())
        x = np.vstack(state["decisions"]) if state["decisions"] else np.empty((0, spec["n_variables"]))
        if len(x):
            f, g, h = accounting.final_vectors(state["problem"], x)
            nd_x, nd_f = nondominated(x, f, g, h)
        else:
            f, g, h = np.empty((0, 8)), np.empty((0, 0)), np.empty((0, 0))
            nd_x, nd_f = x, f
        np.savez_compressed(output / "solutions.npz", X=x, F=f, G=g, H=h, nd_X=nd_x, nd_F=nd_f)
        history_count = len(ledger.history)
        history_groups = np.repeat(np.arange(len(state["per_group_optimization"])),
                                   [g["consumed"] for g in state["per_group_optimization"]])
        if len(history_groups) != history_count:
            raise ArithmeticError("History/group counters differ")
        np.savez_compressed(output / "history.npz",
            X=np.asarray([r[0] for r in ledger.history]).reshape(history_count, state["problem"].n_var),
            F=np.asarray([r[1] for r in ledger.history]).reshape(history_count, 8),
            G=np.asarray([r[2] for r in ledger.history]).reshape(history_count, state["problem"].n_ieq_constr),
            H=np.asarray([r[3] for r in ledger.history]).reshape(history_count, state["problem"].n_eq_constr),
            phase=np.array([r[4] for r in ledger.history]), group=history_groups)
        operation_rows = [*accounting.preparation.history, *accounting.verification.history, *accounting.reevaluation.history]
        np.savez_compressed(output / "operational_history.npz", X=np.array([r[0] for r in operation_rows]),
                            F=np.array([r[1] for r in operation_rows]), phase=np.array([r[4] for r in operation_rows]))
        timings.elapsed("postprocessing", started)
        checkpoint()
        started = (perf_counter(), process_time())
        metrics = dict(igd_plus=None, hypervolume=None, spacing=None, gain_entropy=None)
        if config.get("compute_metrics", True) and reference_path is not None:
            with np.load(reference_path, allow_pickle=False) as ref:
                metrics = indicators(nd_f, ref["F"], metric_reference["ideal"], metric_reference["nadir"], metric_reference["hv_reference_normalized"])
        timings.elapsed("metrics", started)
        actual = accounting.summary()
        shared = state["shared_preparation"]
        shared_queries = shared["ledger"]["evaluations"] if shared else 0
        wall_time = state["wall_accumulated"] + perf_counter() - entry[0]
        cpu_time = state["cpu_accumulated"] + process_time() - entry[1]
        phases = dict(timings.values)
        phases["orchestration_other"] = {"wall_seconds": max(0., wall_time - sum(v["wall_seconds"] for v in phases.values())),
                                         "cpu_seconds": max(0., cpu_time - sum(v["cpu_seconds"] for v in phases.values()))}
        phases["execution_complete"] = {"wall_seconds": wall_time, "cpu_seconds": cpu_time}
        spectrum = state["spectrum"]
        preparation_fields = ("preparation_specific", "anchor_verification", "spectral_simplicial")
        result = {"identity": identity, "problem": config["problem"], "algorithm": config["algorithm"],
            "condition": config["condition"], "seed": config["seed"], "mode": config["mode"],
            "budget_policy": BUDGET_POLICY, "budget_scope": "optimization_only", "budget_total": ledger.limit,
            "optimization_budget": ledger.limit, "evaluations_consumed": ledger.evaluations,
            "optimization_evaluations": ledger.evaluations, "optimization_unused": ledger.limit - ledger.evaluations,
            "optimization_allocations": state["allocations"], "optimization_by_group": state["per_group_optimization"],
            "counters": ledger.summary(), "counters_scope": "optimization_only", "physical_accounting": actual,
            "physical_evaluations_this_run": actual["physical_evaluations_this_run"],
            "mola": state["mola_diagnostics"] if mola_origin else None, "mola_author": mola_origin,
            "memory_peak_rss_bytes": peak_rss_bytes(),
            "individual_functions_this_run": actual["individual_functions_this_run"],
            "run_preparation_queries": accounting.preparation.evaluations,
            "frozen_verification_queries": accounting.verification.evaluations,
            "additional_output_reevaluations": accounting.reevaluation.evaluations,
            "additional_reevaluations": accounting.verification.evaluations + accounting.reevaluation.evaluations,
            "n_objectives": 8, "n_variables": spec["n_variables"],
            "effective_rank": spectrum.effective_rank if spectrum else None,
            "spectral_dimension": spectrum.dimensions["ceil"] if spectrum else None,
            "n_simplices": len(state["groups"]) if spectrum else None,
            "objective_groups": [list(g) for g in state["groups"]], "maximum_overlap": max(state["fractions"], default=0.),
            "nondominated_count": len(nd_f), "solver_status": state["solver_status"],
            "phase_times": phases, "wall_time": wall_time, "cpu_time": cpu_time,
            "preparation_time": sum(phases[k]["wall_seconds"] for k in preparation_fields),
            "preparation_cpu": sum(phases[k]["cpu_seconds"] for k in preparation_fields),
            "timing_convention": "exclusive measured phases plus execution total; frozen spectral phase includes residual/dimension/simplex validation; checkpoints excluded from optimization; final result write not included",
            "shared_preparation": shared, "shared_preparation_queries": shared_queries,
            "shared_preparation_scope": "realized once per instance; historical provenance; no new physical queries and no amortization",
            "shared_preparation_reference": frozen["record_sha256"] if frozen else None,
            "standalone_application_evaluations_estimate": shared_queries + actual["physical_evaluations_this_run"],
            "standalone_application_time_estimate": {"cpu_seconds": cpu_time + (shared["cpu_seconds"] if shared else 0.),
                                                      "wall_seconds": wall_time + (shared["wall_seconds"] if shared else 0.)},
            "shared_preparation_timing_detail": "original artifact costs retained; historical spectral/simplicial sub-times not separately available",
            "reused_decomposition": bool(frozen and config["condition"] in {"DSE", "DSC"}),
            "frozen_load_wall_total": state["frozen_load_wall_total"], "frozen_load_cpu_total": state["frozen_load_cpu_total"],
            "payoff_policy": config["payoff_policy"], "selected_payoff_id": frozen["selection_id"] if frozen else None,
            "selected_payoff_record": frozen["record_sha256"] if frozen else None,
            "payoff_migration_source": frozen.get("migration_source") if frozen else None,
            "shared_migration_verification": frozen.get("migration_verification") if frozen else None,
            "reevaluation_policy": "after search only; full-vector cache first, unique physical misses outside optimization budget",
            "metric_reference_id": metric_reference["reference_id"] if metric_reference else None,
            "metric_reference_record": metric_reference["record_sha256"] if metric_reference else None,
            "metric_normalization": {k: metric_reference[k] for k in ("ideal", "nadir", "hv_reference_normalized")} if metric_reference else None,
            "scientific_final": config["mode"] == "campaign", **metrics}
        if coverage_design_record is not None:
            result.update(coverage_policy="B", coverage_design_sha256=config["coverage_design_sha256"],
                          coverage_design_source_commit="7a8855817a2609149d442260816a1a252fa597c5",
                          shared_coverage_design_preparation=coverage_design_record["times"],
                          shared_coverage_design_preparation_queries=0)
        atomic_json(output / "result.json", result)
        return result
    except BaseException as exc:
        if state is not None:
            flush_optimization()
            actual = unsafe_receipt["physical_accounting"] if unsafe_receipt else state["accounting"].summary()
            if last_checkpoint_sha is not None and unsafe_receipt is None:
                atomic_json(output / "timing_receipt.json", {"checkpoint_sha256": last_checkpoint_sha,
                    "resume_safe": actual["physical_evaluations_this_run"] == last_checkpoint_physical,
                    "timings": state["timings"].values,
                    "wall_time": state["wall_accumulated"] + perf_counter() - entry[0],
                    "cpu_time": state["cpu_accumulated"] + process_time() - entry[1], "physical_accounting": actual})
        else:
            actual = None
        atomic_json(output / "error.json", {"type": type(exc).__name__, "message": str(exc),
            "traceback": traceback.format_exc(), "physical_accounting": actual,
            "evaluations": state["ledger"].summary() if state else None})
        raise
    finally:
        lock.unlink(missing_ok=True)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--allow-campaign", action="store_true")
    parser.add_argument("--problem", choices=NAMES)
    parser.add_argument("--algorithm", choices=["NSGA-II", "NSGA-III", "MOEA/D", "NBI", "MOLA"])
    parser.add_argument("--condition", choices=["Full", "DSE"])
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    result = run(args.config, args.output, resume=args.resume, allow_campaign=args.allow_campaign,
                 overrides={k: getattr(args, k) for k in ("problem", "algorithm", "condition", "seed")})
    print(json.dumps(result, indent=2))


def run_batch(jobs, workers=1):
    """Independent runs only; no shared ledger. Default is sequential, hard cap is two."""
    if workers not in {1, 2}:
        raise ValueError("Use one or two workers")
    if workers == 1:
        return [run(config, output) for config, output in jobs]
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        tasks = [pool.submit(run, config, output) for config, output in jobs]
        return [task.result() for task in tasks]


if __name__ == "__main__":
    main()
