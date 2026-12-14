"""Small infrastructure runs with explicit campaign gates and resumable trajectories."""

import argparse
import json
import os
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import yaml

from .budget import Ledger
from .checkpoint import atomic_json, fingerprint, load, save
from .environment import ROOT, capture, code_hash
from .geometry import select_cover
from .metrics import indicators, nondominated
from .reference_store import DEFAULT_REFERENCE_STORE, load_reference
from .nbi import solve
from .optimizers import evolve, make_optimizer
from .payoff_candidates import HISTORICAL_POLICY, POLICY
from .payoff_store import DEFAULT_STORE, load_selected, restore_for_run
from .problems import NAMES, anchor_decisions, make_problem
from .spectral import decompose


def read_config(path, overrides=None):
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    config.update({k: v for k, v in (overrides or {}).items() if v is not None})
    if config.get("schema") != 1 or config.get("condition") not in {"Full", "DSE"}:
        raise ValueError("Invalid schema or condition")
    if config.get("algorithm") not in {"NSGA-II", "NSGA-III", "MOEA/D", "NBI"}:
        raise ValueError("Unvalidated or unknown algorithm")
    if not isinstance(config.get("seed"), int) or config["seed"] < 0:
        raise ValueError("A nonnegative integer seed is required")
    if not isinstance(config.get("budget"), int) or config["budget"] <= 0:
        raise ValueError("A positive integer budget is required")
    if config.get("mode") not in {"smoke", "campaign"}:
        raise ValueError("Explicit smoke or campaign mode required")
    if config["mode"] == "smoke" and config["budget"] > 1000:
        raise ValueError("Smoke budget is capped at 1000 complete-vector queries")
    spec_path = ROOT / "configs/problems" / f'{config["problem"]}.yaml'
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    if spec["name"] != config["problem"]:
        raise ValueError("Problem metadata mismatch")
    config.setdefault("payoff_policy", POLICY)
    if config["payoff_policy"] not in {HISTORICAL_POLICY, POLICY}:
        raise ValueError("Unknown payoff policy")
    if config["payoff_policy"] == POLICY:
        config.setdefault("payoff_store", DEFAULT_STORE)
        if config["budget"] < 8:
            raise ValueError("Frozen payoff verification requires eight queries")
    active = yaml.safe_load((ROOT / "configs/benchmarks.yaml").read_text())["instances"]
    if config["problem"] not in active:
        raise ValueError("Problem is temporarily inactive in the current study")
    config.setdefault("metric_reference_store", DEFAULT_REFERENCE_STORE)
    return config, spec


def campaign_gate(config, allow_campaign=False):
    if config["mode"] != "campaign":
        return
    if config.get("payoff_policy") == POLICY:
        raise RuntimeError("Final campaign disabled: shared payoff preparation allocation is unresolved")
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    readiness = json.loads((ROOT / "configs/readiness.json").read_text())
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
    config, spec = read_config(config_path, overrides)
    campaign_gate(config, allow_campaign)
    output = Path(output).resolve()
    if config["mode"] == "smoke" and "final" in {p.lower() for p in output.parts}:
        raise ValueError("Smoke results cannot be written into a final directory")
    provenance = capture()
    frozen = None
    frozen_load_wall, frozen_load_cpu = 0., 0.
    if config["payoff_policy"] == POLICY:
        load_started, load_cpu = perf_counter(), process_time()
        store = Path(config["payoff_store"])
        frozen = load_selected(store if store.is_absolute() else ROOT / store, config["problem"], spec)
        frozen_load_wall, frozen_load_cpu = perf_counter() - load_started, process_time() - load_cpu
    metric_reference, reference_path = None, None
    if config.get("compute_metrics", True):
        metric_reference, reference_path = load_reference(config["problem"], spec, config["metric_reference_store"])
    reference_sha = None
    if reference_path and reference_path.exists():
        import hashlib
        reference_sha = hashlib.sha256(reference_path.read_bytes()).hexdigest()
    import hashlib
    from ._legacy.turning import DATA
    data_sha = hashlib.sha256(DATA.read_bytes()).hexdigest() if config["problem"] == "turning" else None
    identity = fingerprint({"config": config, "spec": spec, "code": code_hash(),
                            "packages": provenance["all_packages"], "python": provenance["python"],
                            "reference_sha256": reference_sha, "data_sha256": data_sha,
                            "metric_reference_record": metric_reference["record_sha256"] if metric_reference else None,
                            "selected_payoff": frozen["record_sha256"] if frozen else None})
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
    wall, cpu = perf_counter(), process_time()
    state = None
    try:
        if resume and (output / "checkpoint.json").exists():
            state = load(output, identity)
            state["wall_accumulated"] += frozen_load_wall
            state["cpu_accumulated"] += frozen_load_cpu
            state["frozen_load_wall_total"] += frozen_load_wall
            state["frozen_load_cpu_total"] += frozen_load_cpu
        else:
            problem = make_problem(spec)
            ledger = Ledger(config["budget"])
            prep_wall, prep_cpu = perf_counter(), process_time()
            needs_payoff = frozen is not None or config["condition"] == "DSE" or config["algorithm"] == "NBI"
            ax, payoff, diagnostics, spectrum, points = None, None, [], None, None
            groups, fractions = (tuple(range(8)),), ()
            if needs_payoff:
                if frozen is not None:
                    ax, payoff, frozen_spectrum, frozen_points, frozen_groups, frozen_fractions, diagnostics = restore_for_run(frozen, problem, ledger)
                    if config["condition"] == "DSE":
                        spectrum, points, groups, fractions = frozen_spectrum, frozen_points, frozen_groups, frozen_fractions
                else:
                    ax, payoff, diagnostics = anchor_decisions(config["problem"], problem, ledger)
                if config["condition"] == "DSE" and frozen is None:
                    spectrum = decompose(payoff)
                    if not spectrum.rank:
                        raise ValueError("Zero-rank payoff: no DSE decomposition can be selected")
                    points = spectrum.project(spectrum.dimensions["ceil"])
                    groups, fractions = select_cover(points)
                    if not groups:
                        raise ValueError("No full objective cover exists")
            count = len(groups)
            quotient, remainder = divmod(ledger.remaining, count)
            allocations = [quotient + int(i < remainder) for i in range(count)]
            state = {"problem": problem, "ledger": ledger, "groups": groups,
                     "fractions": fractions, "anchor_x": ax, "payoff": payoff,
                     "spectrum": spectrum, "points": points, "diagnostics": diagnostics,
                     "allocations": allocations, "group": 0, "optimizer": None,
                     "decisions": [], "solver_status": [], "nbi_beta": 0,
                     "preparation_time": perf_counter() - prep_wall + frozen_load_wall,
                     "preparation_cpu": process_time() - prep_cpu + frozen_load_cpu,
                     "wall_accumulated": frozen_load_wall, "cpu_accumulated": frozen_load_cpu,
                     "frozen_load_wall_total": frozen_load_wall, "frozen_load_cpu_total": frozen_load_cpu}
            state["shared_preparation"] = frozen["costs"] if frozen else None
            if needs_payoff:
                np.savez_compressed(output / "decomposition.npz", anchor_x=ax, payoff=payoff,
                                    normalized=spectrum.normalized if spectrum else np.empty(0),
                                    basis=spectrum.basis if spectrum else np.empty(0),
                                    singular=spectrum.singular if spectrum else np.empty(0),
                                    energy=spectrum.energy if spectrum else np.empty(0),
                                    points=points if points is not None else np.empty(0))
            atomic_json(output / "config.json", {"run": config, "instance": spec,
                                                   "environment": provenance, "identity": identity})
            atomic_json(output / "geometry.json", {
                "groups": [list(g) for g in groups], "pair_overlap_fractions": list(fractions),
                "anchor_diagnostics": diagnostics, "zero_based_labels": True,
                "effective_rank": spectrum.effective_rank if spectrum else None,
                "dimension": spectrum.dimensions["ceil"] if spectrum else None,
                "numerical_rank": spectrum.rank if spectrum else None,
                "singular_values": spectrum.singular.tolist() if spectrum else None,
                "exhaustive_candidates": True, "overlap_tolerance": 1e-8,
                "payoff_policy": config["payoff_policy"],
                "selected_payoff_id": frozen["selection_id"] if frozen else None,
                "selected_payoff_record": frozen["record_sha256"] if frozen else None})

        def checkpoint(optimizer=None):
            if optimizer is not None:
                state["optimizer"] = optimizer
            checkpoint_state = dict(state)
            checkpoint_state["wall_accumulated"] += perf_counter() - wall
            checkpoint_state["cpu_accumulated"] += process_time() - cpu
            save(output, identity, checkpoint_state)
            if stop_after is not None and state["ledger"].evaluations >= stop_after:
                raise InterruptedError("Intentional infrastructure checkpoint interruption")

        checkpoint()
        while state["group"] < len(state["groups"]):
            i = state["group"]
            group = state["groups"][i]
            if config["algorithm"] == "NBI":
                state["ledger"].ceiling = state.get("nbi_group_ceiling")
                if state["ledger"].ceiling is None:
                    state["ledger"].ceiling = state["ledger"].evaluations + state["allocations"][i]
                    state["nbi_group_ceiling"] = state["ledger"].ceiling
                from pymoo.util.ref_dirs import get_reference_directions
                betas = get_reference_directions("das-dennis", len(group),
                                                 n_partitions=config.get("nbi_partitions", 1))
                for b in range(state["nbi_beta"], len(betas)):
                    decision, status = solve(state["problem"], group, state["anchor_x"],
                                             state["payoff"], betas[b], state["ledger"],
                                             maxiter=config.get("nbi_maxiter", 100))
                    state["solver_status"].append(dict(group=i, beta=b, **status))
                    if decision is not None:
                        state["decisions"].append(np.atleast_2d(decision))
                    state["nbi_beta"] = b + 1
                    checkpoint()
            else:
                if state["optimizer"] is None:
                    state["optimizer"] = make_optimizer(config["algorithm"], state["problem"],
                                                        group, state["ledger"],
                                                        config["population"], config["seed"] + i)
                decisions = evolve(state["optimizer"], state["allocations"][i], checkpoint)
                state["decisions"].append(decisions)
                state["solver_status"].append({"group": i, "status": "allocation_completed"})
            state["optimizer"] = None
            state["ledger"].ceiling = None
            state.pop("nbi_group_ceiling", None)
            state["group"] += 1
            state["nbi_beta"] = 0
            checkpoint()
        ledger = state["ledger"]
        x = np.vstack(state["decisions"]) if state["decisions"] else np.empty((0, spec["n_variables"]))
        if len(x):
            f, g, h = _last_evaluations(ledger, x)
            nd_x, nd_f = nondominated(x, f, g, h)
        else:
            f, g, h = np.empty((0, 8)), np.empty((0, 0)), np.empty((0, 0))
            nd_x, nd_f = x, f
        np.savez_compressed(output / "solutions.npz", X=x, F=f, G=g, H=h, nd_X=nd_x, nd_F=nd_f)
        np.savez_compressed(output / "history.npz", X=np.array([r[0] for r in ledger.history]),
                            F=np.array([r[1] for r in ledger.history]),
                            phase=np.array([r[4] for r in ledger.history]))
        metrics = dict(igd_plus=None, hypervolume=None, spacing=None, gain_entropy=None)
        if config.get("compute_metrics", True) and reference_path and reference_path.exists():
            with np.load(reference_path, allow_pickle=False) as ref:
                metrics = indicators(nd_f, ref["F"], metric_reference["ideal"], metric_reference["nadir"], metric_reference["hv_reference_normalized"])
        spectrum = state["spectrum"]
        result = {"metric_reference_id": metric_reference["reference_id"] if metric_reference else None,
                  "metric_reference_record": metric_reference["record_sha256"] if metric_reference else None,
                  "metric_normalization": {k: metric_reference[k] for k in ("ideal", "nadir", "hv_reference_normalized")} if metric_reference else None,
                  "identity": identity, "problem": config["problem"], "algorithm": config["algorithm"],
                  "condition": config["condition"], "seed": config["seed"], "mode": config["mode"],
                  "n_objectives": 8, "n_variables": spec["n_variables"],
                  "effective_rank": spectrum.effective_rank if spectrum else None,
                  "spectral_dimension": spectrum.dimensions["ceil"] if spectrum else None,
                  "n_simplices": len(state["groups"]) if spectrum else None,
                  "objective_groups": [list(g) for g in state["groups"]],
                  "maximum_overlap": max(state["fractions"], default=0.) if spectrum else None,
                  "budget_total": ledger.limit, "evaluations_consumed": ledger.evaluations,
                  "counters": ledger.summary(), "preparation_time": state["preparation_time"],
                  "preparation_cpu": state["preparation_cpu"],
                  "wall_time": state["wall_accumulated"] + perf_counter() - wall,
                  "cpu_time": state["cpu_accumulated"] + process_time() - cpu,
                  "nondominated_count": len(nd_f), "solver_status": state["solver_status"],
                  "reused_decomposition": bool(frozen and config["condition"] == "DSE"),
                  "additional_reevaluations": ledger.phases.get("frozen_payoff_verification", 0),
                  "additional_output_reevaluations": 0,
                  "payoff_policy": config["payoff_policy"],
                  "selected_payoff_id": frozen["selection_id"] if frozen else None,
                  "selected_payoff_record": frozen["record_sha256"] if frozen else None,
                  "frozen_verification_queries": ledger.phases.get("frozen_payoff_verification", 0),
                  "shared_preparation": state["shared_preparation"],
                  "payoff_migration_source": frozen.get("migration_source") if frozen else None,
                  "shared_migration_verification": frozen.get("migration_verification") if frozen else None,
                  "shared_preparation_queries": state["shared_preparation"]["ledger"]["evaluations"] if state["shared_preparation"] else 0,
                  "inclusive_queries_if_full_shared_charge": ledger.evaluations + (state["shared_preparation"]["ledger"]["evaluations"] if state["shared_preparation"] else 0),
                  "shared_preparation_allocation": "unresolved; campaign blocked" if frozen else "historical per-run preparation",
                  "frozen_load_wall_total": state["frozen_load_wall_total"],
                  "frozen_load_cpu_total": state["frozen_load_cpu_total"],
                  "reevaluation_policy": "charged frozen-anchor checks; outputs reuse charged full vectors" if frozen else "reuse full vectors already charged to ledger",
                  "scientific_final": config["mode"] == "campaign", **metrics}
        atomic_json(output / "result.json", result)
        return result
    except BaseException as exc:
        atomic_json(output / "error.json", {"type": type(exc).__name__, "message": str(exc),
                                            "traceback": traceback.format_exc(),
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
    parser.add_argument("--algorithm", choices=["NSGA-II", "NSGA-III", "MOEA/D", "NBI"])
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
    with ProcessPoolExecutor(max_workers=workers) as pool:
        tasks = [pool.submit(run, config, output) for config, output in jobs]
        return [task.result() for task in tasks]


if __name__ == "__main__":
    main()
