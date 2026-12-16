"""Fresh 192-case study orchestration; frozen methodology and local histories."""

import hashlib
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import numpy as np
import yaml

from .adaptive_dsc import ACTIVE, DEFAULT_STORE, load as load_payoff
from .adaptive_performance import audit_output
from .checkpoint import atomic_json, fingerprint
from .coverage_pilot import audit_view
from .environment import ROOT, code_hash
from .history_protocols import sha256
from .problems import make_problem
from .runner import run

CONFIG = ROOT / "configs/cumulative_archive_pilot.yaml"
REPORT = ROOT / "reports/validation/cumulative_archive_performance"
BRANCH = "validation/cumulative-archive-performance"
BASE = "26ac8f3f926f2a350849aaaab5eecf71b53d93de"
ALGORITHMS = ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA")
SEEDS = (202612151, 202612152, 202612153)


def settings():
    s = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    if (
        s["benchmarks"] != list(ACTIVE)
        or s["algorithms"] != list(ALGORITHMS)
        or s["seeds"] != list(SEEDS)
        or s["conditions"] != ["Full", "DSC"]
        or s["population"] != 48
        or s["budget"] != 50000
        or s["expected_runs"] != 192
        or s["campaign_enabled"]
        or s["nbi_enabled"]
        or s["reuse_previous_searches"]
    ):
        raise ValueError("The authorized eight-benchmark/192-case protocol differs")
    if (
        s["payoff_policy"] != "adaptive-dsc-maximin-v1"
        or s["payoff_store"] != DEFAULT_STORE
        or s["protocols"] != ["history_nd", "history_equal"]
        or s["primary_archive"]
        != "all_paid_feasible_optimization_vectors_global_ND_eight_objectives"
        or s["local_prefilter"]
        or s["operational_anchor_checks_in_archive"]
        or s["search_compute_metrics"]
        or s["new_geometry_audits"]
        or s["new_graphs"]
        or not s["exact_hv_only"]
        or not s["require_explicit_reference_dependency_acknowledgement"]
        or not 0 < s["hv_case_seconds"] <= 2
        or not 0 < s["hv_stage_seconds"] <= 60
        or not 1 <= s["search_workers_maximum"] <= 2
        or not 1 <= s["analysis_workers_maximum"] <= 2
        or s["mola_parameters"]
        != dict(refinement=0.4, grids=30, archive_size=100, checkpoint_interval=1000)
        or s["checkpoint_interval_evaluations"] != 5000
        or s["equal_cardinality"]["evolved_capacity"] != 48
        or s["equal_cardinality"]["mola_capacity"] != 100
    ):
        raise ValueError("Frozen archive/algorithm/resource protocol differs")
    return s


def reference_boundary_report():
    """Targeted source/provenance finding, not a new geometric audit."""
    source = (ROOT / "scripts/prepare_adaptive_dsc.py").read_text(encoding="utf-8")
    method = (ROOT / "src/dse/adaptive_dsc.py").read_text(encoding="utf-8")
    expected = 'prepare(name, make_problem(spec(name)), reference["ideal"], reference["nadir"])'
    if expected not in source or 'minimum_distance(row["payoff"], ideal, nadir)' not in method:
        raise ValueError("Reference-boundary source changed: review required")
    return dict(
        held_out_boundary_compliant=False,
        violation="Frozen payoff maximin uses nadir-ideal from the metric-reference registry",
        source=[
            "scripts/prepare_adaptive_dsc.py:320",
            "src/dse/adaptive_dsc.py:60",
            "src/dse/adaptive_dsc.py:199",
            "src/dse/adaptive_dsc.py:407",
        ],
        empirical_scale_cases=["dtlz5", "wfg3"],
        full_reference_front_used_to_rank_B_families=False,
        reference_inputs_passed_to_optimizers=False,
        reference_used_by_diversity_selector=False,
        counterfactual_effect_on_selected_payoffs="not tested or claimed",
        geometry_or_payoff_regeneration=False,
        required_acknowledgement="--acknowledge-reference-scale-dependency",
    )


def frozen_design(name, s=None):
    s = settings() if s is None else s
    path = ROOT / f"reports/validation/maximum_geometric_coverage/cases/{name}-B.json"
    if sha256(path) != s["design_sha256"][name]:
        raise ValueError(f"Frozen maximum-coverage design changed: {name}")
    d = json.loads(path.read_text(encoding="utf-8"))
    if d["certification"] != "OPTIMAL_DISCRETE_WITH_NUMERICAL_GEOMETRY" or d["problem"] != name:
        raise ValueError("Uncertified frozen design")
    return d


def plan(report=REPORT):
    s = settings()
    jobs = []
    for seed in SEEDS:
        for name in ACTIVE:
            design = frozen_design(name, s)
            for algorithm in ALGORITHMS:
                for condition in ("Full", "DSC"):
                    key = f"{name}-{algorithm.replace('/', '')}-{condition}-{seed}"
                    cfg = dict(
                        schema=1,
                        mode="pilot",
                        problem=name,
                        algorithm=algorithm,
                        condition=condition,
                        seed=seed,
                        budget=50000,
                        population=48,
                        payoff_policy=s["payoff_policy"],
                        payoff_store=s["payoff_store"],
                        budget_policy="optimization-only-v1",
                        compute_metrics=False,
                        checkpoint_interval_evaluations=5000,
                        cumulative_study=s["study_id"],
                    )
                    if condition == "DSC":
                        cfg["coverage_design_sha256"] = s["design_sha256"][name]
                    if algorithm == "MOLA":
                        cfg["mola_parameters"] = s["mola_parameters"].copy()
                    output = (report / "raw/search" / key).resolve()
                    if not output.is_relative_to((report / "raw/search").resolve()):
                        raise ValueError("Search output escaped this fresh study")
                    jobs.append(
                        dict(
                            key=key,
                            config=cfg,
                            output=str(output),
                            groups=[list(range(8))] if condition == "Full" else design["groups"],
                        )
                    )
    if len(jobs) != 192 or len({j["output"] for j in jobs}) != 192:
        raise ArithmeticError("Expected 192 independent output directories")
    return jobs


def prepare():
    s = settings()
    REPORT.mkdir(parents=True, exist_ok=True)
    jobs = plan()
    boundary = reference_boundary_report()
    contract = ROOT / "AGENTS.md"
    archive_rule = next(
        (
            line
            for line in contract.read_text(encoding="utf-8").splitlines()
            if line.startswith("- Main archive:")
        ),
        None,
    )
    if not archive_rule:
        raise ValueError("Missing global accumulated-archive contract in AGENTS.md")
    frozen_inputs = {}
    for name in ACTIVE:
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        payoff = load_payoff(ROOT / DEFAULT_STORE, name, spec)
        design = frozen_design(name, s)
        if payoff["record_sha256"] != design["payoff_record"]:
            raise ValueError("Frozen payoff pointer and B design differ")
        frozen_inputs[name] = dict(
            payoff_record=payoff["record_sha256"],
            payoff_file_sha256=sha256(ROOT / design["frozen_record"]),
            normalization_reference_record=payoff["normalization_record_sha256"],
        )
    stable = dict(
        study_id=s["study_id"],
        base_commit=BASE,
        branch=BRANCH,
        code_sha256=code_hash(),
        settings_sha256=sha256(CONFIG),
        archive_contract=archive_rule,
        designs=s["design_sha256"],
        frozen_inputs=frozen_inputs,
        expected_runs=192,
        expected_optimization_evaluations=9600000,
        previous_search_results_reused=False,
    )
    path = REPORT / "preparation.json"
    if path.exists():
        before = json.loads(path.read_text(encoding="utf-8"))
        if before != stable:
            raise ValueError("Study identity differs; do not overwrite an existing campaign")
    else:
        atomic_json(path, stable)
    atomic_json(REPORT / "reference_boundary.json", boundary)
    atomic_json(
        REPORT / "plan.json",
        [
            dict(
                case=j["key"],
                problem=j["config"]["problem"],
                algorithm=j["config"]["algorithm"],
                condition=j["config"]["condition"],
                seed=j["config"]["seed"],
                budget=50000,
                groups=j["groups"],
                output=Path(j["output"]).relative_to(ROOT).as_posix(),
            )
            for j in jobs
        ],
    )
    for job in jobs:
        p = REPORT / "raw/configs" / f"{job['key']}.yaml"
        p.parent.mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(job["config"], sort_keys=False)
        if p.exists() and p.read_text(encoding="utf-8") != text:
            raise ValueError("Immutable case configuration differs")
        if not p.exists():
            p.write_text(text, encoding="utf-8", newline="\n")
    atomic_json(
        REPORT / "readiness.json",
        dict(
            prepared=True,
            held_out_boundary_compliant=False,
            execute_requires_explicit_reference_dependency_acknowledgement=True,
            completed_production_runs=sum(
                json.loads(p.read_text()).get("status") == "completed"
                for p in (REPORT / "cases/search").glob("*.json")
            ),
            search_cases_started=len(list((REPORT / "cases/search").glob("*.json"))),
            campaign_enabled=False,
            automatic_main_merge=False,
        ),
    )
    return stable


def load_design_for_run(config, payoff):
    if config.get("cumulative_study") != settings()["study_id"]:
        raise ValueError("Wrong study")
    if config["condition"] == "Full":
        return None
    d = frozen_design(config["problem"])
    if d["payoff_record"] != payoff["record_sha256"]:
        raise ValueError("Frozen B/payoff binding differs")
    return d


def bind_design(d, payoff, points):
    if (
        d["payoff_record"] != payoff["record_sha256"]
        or hashlib.sha256(np.asarray(points).tobytes()).hexdigest() != d["projection_sha256"]
    ):
        raise ValueError("Frozen B projection differs")
    # Admissibility/geometry were certified before this pilot; no new search/audit.
    return tuple(tuple(g) for g in d["groups"]), tuple(d["pair_overlaps"])


def execute_case(job):
    cfg = job["config"]
    output = Path(job["output"])
    authorized = next((j for j in plan() if j["key"] == job["key"]), None)
    if authorized != job:
        raise ValueError("Only the frozen fresh-study plan may execute")
    target = REPORT / "cases/search" / f"{job['key']}.json"
    expected = fingerprint(dict(config=cfg, code=code_hash(), output=str(output)))
    if target.exists():
        old = json.loads(target.read_text(encoding="utf-8"))
        if old.get("status") == "completed":
            if old["study_identity"] != expected:
                raise ValueError("Completed case is incompatible")
            for name, digest in old["artifact_hashes"].items():
                if sha256(output / name) != digest:
                    raise ValueError("Completed history/result integrity changed")
            return dict(case=job["key"], status="completed", failure=None, reused=True)
    record = dict(
        case=job["key"],
        study_identity=expected,
        config=cfg,
        output=output.relative_to(ROOT).as_posix(),
        status="starting",
        failure=None,
    )
    entered = perf_counter()
    try:
        spec = yaml.safe_load((ROOT / f"configs/problems/{cfg['problem']}.yaml").read_text())
        payoff = load_payoff(ROOT / DEFAULT_STORE, cfg["problem"], spec)
        design = frozen_design(cfg["problem"])
        recovered = (output / "result.json").exists()
        model = make_problem(spec)
        cls = type(model)
        original = cls._evaluate
        calls = [0]

        def counted(self, x, out, *args, **kwargs):
            calls[0] += len(x)
            return original(self, x, out, *args, **kwargs)

        resume = recovered or (output / "checkpoint.json").exists()
        prior = 0
        if resume and not recovered:
            receipt = json.loads((output / "timing_receipt.json").read_text())
            if not receipt["resume_safe"]:
                raise RuntimeError("Unsafe physical-query rollback refused; no automatic restart")
            prior = receipt["physical_accounting"]["physical_evaluations_this_run"]
        record["status"] = "searching"
        atomic_json(target, record)
        with (
            patch.object(cls, "_evaluate", counted),
            patch("dse.runner.make_problem", return_value=model),
            patch("dse.runner.load_coverage_design", side_effect=load_design_for_run),
            patch("dse.runner.bind_coverage_design", side_effect=bind_design),
            patch("dse.runner.indicators", side_effect=AssertionError("Metrics must be deferred")),
        ):
            result = run(REPORT / "raw/configs" / f"{job['key']}.yaml", output, resume=resume)
        if not recovered and prior + calls[0] != result["physical_evaluations_this_run"]:
            raise ArithmeticError("Observed model-call count differs")
        if recovered and calls[0]:
            raise ArithmeticError("Completed receipt recovery made new physical queries")
        observed = calls[0]
        if (
            result["optimization_evaluations"] != 50000
            or result["frozen_verification_queries"] != 8
            or result["run_preparation_queries"] != 0
            or result["physical_evaluations_this_run"] != 50008
            or result["additional_output_reevaluations"] != 0
            or result["objective_groups"] != job["groups"]
            or any(
                result[k] is not None
                for k in ("igd_plus", "hypervolume", "spacing", "gain_entropy")
            )
        ):
            raise ArithmeticError("Search budget/scope/deferred-evaluation contract differs")
        audit = audit_output(output, result, spec, audit_view(payoff, design))
        hashes = {
            name: sha256(output / name) for name in ("history.npz", "solutions.npz", "result.json")
        }
        record.update(
            status="completed",
            result=result,
            audit=audit,
            artifact_hashes=hashes,
            observed_physical_queries=observed,
            recovered_completed_receipt=recovered,
            task_wall_seconds=perf_counter() - entered,
        )
    except Exception as exc:
        record.update(status="failed", failure=f"{type(exc).__name__}: {exc}")
    atomic_json(target, record)
    return dict(case=job["key"], status=record["status"], failure=record["failure"], reused=False)
