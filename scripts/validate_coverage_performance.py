"""Exactly 24 B searches, with 48 historical Full/A results reused unchanged.

No geometric search, historical HV, convergence analysis or plotting is performed.
"""
# ruff: noqa: E402

import os

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import argparse
import csv
import hashlib
import io
import json
import multiprocessing
import subprocess
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from statistics import median
from time import perf_counter, process_time
from unittest.mock import patch

import numpy as np
import yaml

from dse.adaptive_dsc import load as load_payoff, DEFAULT_STORE
from dse.adaptive_performance import audit_output
from dse.checkpoint import atomic_json
from dse.coverage_pilot import DESIGNS, load_design, audit_view
from dse.environment import ROOT, code_hash
from dse.evolutionary_analysis import relative_gain
from dse.problems import make_problem
from dse.resources import peak_rss_bytes
from dse.runner import run
from validate_adaptive_performance import memory_status

REPORT = ROOT / "reports/validation/coverage_performance"
BASELINE = "64021e6cf3ef81f4cf52989da9efbf226e6ee935"
BASELINE_CSV = "reports/validation/adaptive_dsc_performance/results.csv"
BASELINE_SHA = "746f0840e6a31722a6e5dac8da250d25d0fa9e152cd8afd637c31395c2955c72"
ALGORITHMS = ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA")
PROBLEMS = ("maf8", "maf9")
SEEDS = (202612151, 202612152, 202612153)
METRICS = (
    "igd_plus",
    "hypervolume",
    "spacing",
    "gain_entropy",
    "nondominated_count",
    "returned_final_count",
    "cpu_time",
    "wall_time",
    "memory_peak_rss_bytes",
)


def baseline():
    original = subprocess.run(
        ["git", "show", f"{BASELINE}:{BASELINE_CSV}"], cwd=ROOT, capture_output=True, check=True
    ).stdout
    assert hashlib.sha256(original).hexdigest() == BASELINE_SHA
    assert (ROOT / BASELINE_CSV).read_bytes() == original, (
        "Historical results must remain unchanged"
    )
    rows = [
        r for r in csv.DictReader(io.StringIO(original.decode("utf-8"))) if r["problem"] in PROBLEMS
    ]
    assert len(rows) == 48
    assert {(r["problem"], r["algorithm"], r["condition"], int(r["seed"])) for r in rows} == {
        (p, a, c, s) for p in PROBLEMS for a in ALGORITHMS for c in ("Full", "DSC") for s in SEEDS
    }
    return rows


def jobs():
    settings = yaml.safe_load((ROOT / "configs/coverage_performance.yaml").read_text())
    assert settings["problems"] == list(PROBLEMS) and settings["algorithms"] == list(ALGORITHMS)
    assert settings["seeds"] == list(SEEDS) and settings["new_searches"] == 24
    assert not settings["campaign_enabled"] and not settings["history_hypervolume"]
    result = []
    for seed in SEEDS:
        for name in PROBLEMS:
            for algorithm in ALGORITHMS:
                key = f"{name}-{algorithm.replace('/', '')}-B-{seed}"
                cfg = dict(
                    schema=1,
                    mode="pilot",
                    problem=name,
                    algorithm=algorithm,
                    condition="DSC",
                    seed=seed,
                    budget=50000,
                    population=48,
                    payoff_policy=settings["payoff_policy"],
                    payoff_store=settings["payoff_store"],
                    budget_policy="optimization-only-v1",
                    compute_metrics=True,
                    checkpoint_interval_evaluations=5000,
                    coverage_design="B",
                    coverage_design_sha256=DESIGNS[name],
                )
                if algorithm == "MOLA":
                    cfg["mola_parameters"] = dict(settings["mola_parameters"])
                path = REPORT / "raw/configs" / f"{key}.yaml"
                path.parent.mkdir(parents=True, exist_ok=True)
                content = yaml.safe_dump(cfg, sort_keys=False)
                if path.exists():
                    assert path.read_text(encoding="utf-8") == content, (
                        "Immutable case configuration differs"
                    )
                else:
                    path.write_text(content, encoding="utf-8", newline="\n")
                result.append(
                    dict(key=key, config=str(path), output=str(REPORT / "raw/search" / key))
                )
    assert len(result) == 24
    return result


def execute(job):
    entered = perf_counter()
    path = REPORT / "cases" / f"{job['key']}.json"
    cfg = yaml.safe_load(Path(job["config"]).read_text())
    if path.exists():
        previous = json.loads(path.read_text())
        if previous.get("phase") == "completed":
            assert previous["source_code_sha256"] == code_hash()
            return dict(case=job["key"], phase="completed", failure=None, reused=True)
    record = dict(
        case=job["key"],
        problem=cfg["problem"],
        algorithm=cfg["algorithm"],
        policy="B",
        seed=cfg["seed"],
        phase="setup",
        failure=None,
        output=Path(job["output"]).relative_to(ROOT).as_posix(),
    )
    try:
        spec = yaml.safe_load((ROOT / f"configs/problems/{cfg['problem']}.yaml").read_text())
        payoff = load_payoff(ROOT / DEFAULT_STORE, cfg["problem"], spec)
        design = load_design(cfg, payoff)
        model = make_problem(spec)
        cls = type(model)
        original = cls._evaluate
        calls = [0]

        def counted(self, x, out, *args, **kwargs):
            calls[0] += len(x)
            return original(self, x, out, *args, **kwargs)

        output = Path(job["output"])
        prior = 0
        resume = (output / "checkpoint.json").exists()
        if resume:
            receipt = json.loads((output / "timing_receipt.json").read_text())
            assert receipt["resume_safe"], "Unsafe physical-query rollback refused"
            prior = receipt["physical_accounting"]["physical_evaluations_this_run"]
        record["phase"] = "optimization"
        atomic_json(path, record)
        with (
            warnings.catch_warnings(record=True) as caught,
            patch.object(cls, "_evaluate", counted),
            patch("dse.runner.make_problem", return_value=model),
        ):
            warnings.simplefilter("always")
            result = run(job["config"], output, resume=resume)
        assert prior + calls[0] == result["physical_evaluations_this_run"] == 50008
        assert (
            result["optimization_evaluations"] == 50000
            and result["frozen_verification_queries"] == 8
        )
        assert result["run_preparation_queries"] == result["additional_output_reevaluations"] == 0
        assert result["coverage_design_sha256"] == DESIGNS[cfg["problem"]]
        audit = audit_output(output, result, spec, audit_view(payoff, design))
        with np.load(output / "decomposition.npz", allow_pickle=False) as data:
            np.testing.assert_array_equal(data["payoff"], np.array(payoff["selected"]["payoff"]))
            np.testing.assert_array_equal(
                data["points"], np.array(payoff["selected"]["geometry"]["projection"])
            )
        record.update(
            phase="completed",
            result=result,
            audit=audit,
            model_counter_verified=True,
            new_physical_queries=calls[0],
            previous_physical_queries=prior,
            source_code_sha256=code_hash(),
            source_commit=source_commit(),
            warnings=sorted({f"{w.category.__name__}: {w.message}" for w in caught}),
            worker_resources=dict(
                cpu_seconds=process_time(),
                task_wall_seconds=perf_counter() - entered,
                peak_rss_bytes=peak_rss_bytes(),
            ),
        )
    except Exception as exc:
        record.update(failure=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    atomic_json(path, record)
    return dict(case=job["key"], phase=record["phase"], failure=record["failure"], reused=False)


def search():
    baseline()
    queue = jobs()
    memory = memory_status()
    workers = 2 if (memory["available_bytes"] or 0) >= 2 * 1165337600 + 2147483648 else 1
    atomic_json(
        REPORT / "resources.json",
        dict(
            max_workers=workers,
            blas_threads=1,
            fresh_process_per_case=True,
            memory_before=memory,
            worker_estimate_bytes=1165337600,
            reserve_bytes=2147483648,
            history_analysis_workers=0,
        ),
    )
    active = {}
    done = []
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1
    ) as pool:
        while queue or active:
            available = memory_status()["available_bytes"] or 0
            slots = workers if available >= 2 * 1165337600 + 2147483648 else 1
            while queue and len(active) < slots and not (REPORT / "STOP_NEW_SEARCHES").exists():
                job = queue.pop(0)
                active[pool.submit(execute, job)] = job
            if not active:
                break
            finished, _ = wait(active, timeout=1, return_when=FIRST_COMPLETED)
            for future in finished:
                done.append(future.result())
                active.pop(future)
                atomic_json(
                    REPORT / "search_status.json",
                    dict(
                        completed=sum(r["phase"] == "completed" for r in done),
                        failed=sum(bool(r["failure"]) for r in done),
                        total=24,
                        cases=done,
                    ),
                )
                if len(done) % 6 == 0 or done[-1]["failure"]:
                    print(
                        f"B {len(done)}/24; failures={sum(bool(r['failure']) for r in done)}",
                        flush=True,
                    )
    if len(done) != 24 or any(r["failure"] for r in done):
        raise RuntimeError("Incomplete/failed cases preserved; inspect search_status.json")


def write_csv(name, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with (REPORT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in row.items()}
            for row in rows
        )


def consolidate():
    previous = baseline()
    rows = []
    for r in previous:
        policy = "Full" if r["condition"] == "Full" else "A"
        key = f"{r['problem']}-{r['algorithm'].replace('/', '')}-{r['condition']}-{r['seed']}"
        rows.append(
            dict(
                problem=r["problem"],
                algorithm=r["algorithm"],
                policy=policy,
                seed=int(r["seed"]),
                **{k: float(r[k]) if r[k] else None for k in METRICS},
                optimization_evaluations=50000,
                physical_evaluations=int(r["physical_evaluations_this_run"]),
                selected_payoff_record=r["selected_payoff_record"],
                metric_reference_record=r["metric_reference_record"],
                metric_normalization=json.loads(r["metric_normalization"]),
                allocations=json.loads(r["optimization_allocations"]),
                phase_times=json.loads(r["phase_times"]),
                source_commit=BASELINE,
                reused=True,
                history_path=f"reports/validation/adaptive_dsc_performance/raw/search/{key}/history.npz",
            )
        )
    b_records = []
    failures = []
    for path in sorted((REPORT / "cases").glob("*.json")):
        record = json.loads(path.read_text())
        if record["phase"] != "completed" or record["failure"]:
            failures.append({k: record.get(k) for k in ("case", "phase", "failure")})
            continue
        r = record["result"]
        b_records.append(record)
        rows.append(
            dict(
                problem=r["problem"],
                algorithm=r["algorithm"],
                policy="B",
                seed=r["seed"],
                **{
                    k: (record["audit"]["final_returned"] if k == "returned_final_count" else r[k])
                    for k in METRICS
                },
                optimization_evaluations=r["optimization_evaluations"],
                physical_evaluations=r["physical_evaluations_this_run"],
                selected_payoff_record=r["selected_payoff_record"],
                metric_reference_record=r["metric_reference_record"],
                metric_normalization=r["metric_normalization"],
                allocations=r["optimization_allocations"],
                phase_times=r["phase_times"],
                source_commit=record["source_commit"],
                reused=False,
                coverage_design_sha256=r["coverage_design_sha256"],
                history_path=record["output"] + "/history.npz",
            )
        )
    assert len(b_records) == 24 and not failures
    assert (
        len(rows) == 72
        and len({(r["problem"], r["algorithm"], r["policy"], r["seed"]) for r in rows}) == 72
    )
    assert sum(r["result"]["optimization_evaluations"] for r in b_records) == 1200000
    assert sum(r["result"]["physical_evaluations_this_run"] for r in b_records) == 1200192
    assert len({r["source_code_sha256"] for r in b_records}) == 1
    assert b_records[0]["source_code_sha256"] == code_hash()
    for name in PROBLEMS:
        cohort = [r for r in rows if r["problem"] == name]
        assert len({r["selected_payoff_record"] for r in cohort}) == 1
        assert len({r["metric_reference_record"] for r in cohort}) == 1
        assert len({json.dumps(r["metric_normalization"], sort_keys=True) for r in cohort}) == 1
    medians = []
    summary = []
    paired = []
    for name in PROBLEMS:
        for algorithm in ALGORITHMS:
            by = {}
            for policy in ("Full", "A", "B"):
                cohort = [
                    r
                    for r in rows
                    if (r["problem"], r["algorithm"], r["policy"]) == (name, algorithm, policy)
                ]
                assert len(cohort) == 3
                value = dict(
                    problem=name,
                    algorithm=algorithm,
                    policy=policy,
                    n=3,
                    **{
                        k: median([r[k] for r in cohort if r[k] is not None])
                        if any(r[k] is not None for r in cohort)
                        else None
                        for k in METRICS
                    },
                )
                medians.append(value)
                by[policy] = value
            value = dict(problem=name, algorithm=algorithm)
            for k in METRICS:
                value.update({f"{k}_{policy}": by[policy][k] for policy in ("Full", "A", "B")})
                if k not in ("nondominated_count", "returned_final_count"):
                    for base in ("Full", "A"):
                        gain = relative_gain(
                            by[base][k],
                            by["B"][k],
                            minimize=k not in ("hypervolume", "gain_entropy"),
                        )
                        value.update(
                            {
                                f"{k}_B_vs_{base}_{field}": gain[field]
                                for field in ("percent", "classification", "baseline_zero")
                            }
                        )
            summary.append(value)
            for seed in SEEDS:
                item = dict(problem=name, algorithm=algorithm, seed=seed)
                matched = {
                    r["policy"]: r
                    for r in rows
                    if (r["problem"], r["algorithm"], r["seed"]) == (name, algorithm, seed)
                }
                for k in METRICS:
                    item.update({f"{k}_{p}": matched[p][k] for p in ("Full", "A", "B")})
                    if k not in ("nondominated_count", "returned_final_count"):
                        for base in ("Full", "A"):
                            gain = relative_gain(
                                matched[base][k],
                                matched["B"][k],
                                minimize=k not in ("hypervolume", "gain_entropy"),
                            )
                            item[f"{k}_B_vs_{base}_percent"] = gain["percent"]
                            item[f"{k}_B_vs_{base}_classification"] = gain["classification"]
                paired.append(item)
    write_csv("results.csv", rows)
    write_csv("medians.csv", medians)
    write_csv("gains.csv", summary)
    write_csv("paired_gains.csv", paired)
    text = "# Pilotos B: MaF8/MaF9\n\n24 buscas novas, 1.200.000 avaliações de otimização e 192 verificações de âncoras. 48 resultados Full/A reutilizados do commit 64021e6, sem novas buscas dessas condições. Arquivo final retornado e filtro ND global, sem substituição pelo histórico.\n\n"
    text += "| Benchmark | Algoritmo | IGD+ Full/A/B | B vs A (%) | B vs Full (%) | HV Full/A/B | B vs A (%) | B vs Full (%) | ND Full/A/B | CPU Full/A/B (s) |\n|---|---|---|---:|---:|---|---:|---:|---|---|\n"

    def fmt(v):
        return "indefinido" if v is None else f"{v:.6g}"

    for r in summary:

        def triples(metric):
            return "/".join(fmt(r[f"{metric}_{p}"]) for p in ("Full", "A", "B"))

        text += f"| {r['problem'].upper()} | {r['algorithm']} | {triples('igd_plus')} | {fmt(r['igd_plus_B_vs_A_percent'])} | {fmt(r['igd_plus_B_vs_Full_percent'])} | {triples('hypervolume')} | {fmt(r['hypervolume_B_vs_A_percent'])} | {fmt(r['hypervolume_B_vs_Full_percent'])} | {triples('nondominated_count')} | {triples('cpu_time')} |\n"
    text += "\nPercentuais positivos favorecem B; base zero com mudança mantém percentual indefinido e direção em gains.csv. São medianas de três sementes, sem inferência confirmatória. [Resultados individuais](results.csv), [medianas de todos os indicadores](medians.csv), [ganhos](gains.csv), [pares por semente](paired_gains.csv).\n\n"
    text += "Limitações: B possui seis arquivos por execução, contra dois em MaF8 A e três em MaF9 A. Capacidades antes do filtro global: 48×K nos evolutivos e 100×K no MOLA. Cardinalidade e menor orçamento por grupo (8.333–8.334) são fatores de interpretação. Os tempos reutilizados pertencem à coleta anterior, que tinha análise IGD do histórico concorrente; B não executa essa análise. CPU/wall incluem fases do executor, inclusive checkpoints e indicadores finais, com separação no CSV. Os grupos B foram apenas carregados do commit 7a88558; referências não participaram de seleção.\n\n"
    text += "Históricos completos X/F/G/H/fase/grupo e checkpoints B permanecem em raw/search. Não foi calculado HV do histórico, nem gerado gráfico. Falhas de busca: 0. Campanha desativada; MOLA limitado aos pilotos; NBI desativado.\n"
    (REPORT / "summary.md").write_text(text, encoding="utf-8", newline="\n")
    inventory = []
    for r in b_records:
        for file in sorted((ROOT / r["output"]).iterdir()):
            if file.is_file():
                digest = hashlib.sha256()
                with file.open("rb") as stream:
                    while chunk := stream.read(1024 * 1024):
                        digest.update(chunk)
                inventory.append(
                    dict(
                        path=file.relative_to(ROOT).as_posix(),
                        bytes=file.stat().st_size,
                        sha256=digest.hexdigest(),
                    )
                )
    write_csv("local_artifacts.csv", inventory)
    counts = {
        metric: {
            base: {
                label: sum(r[f"{metric}_B_vs_{base}_classification"] == label for r in summary)
                for label in ("improves", "worsens", "ties", "unavailable")
            }
            for base in ("Full", "A")
        }
        for metric in ("igd_plus", "hypervolume")
    }
    atomic_json(
        REPORT / "manifest.json",
        dict(
            new_searches=24,
            reused_results=48,
            consolidated_rows=72,
            optimization_queries=1200000,
            anchor_verification_queries=192,
            physical_queries=1200192,
            integration_model_queries=0,
            failed_cases=failures,
            history_hv_calculated=False,
            new_graphs=0,
            baseline_commit=BASELINE,
            baseline_csv_sha256=BASELINE_SHA,
            source_commit=b_records[0]["source_commit"],
            source_code_sha256=code_hash(),
            design_sha256=DESIGNS,
            counts=counts,
            campaign_enabled=False,
            nbi_enabled=False,
            automatic_main_merge=False,
            baseline_concurrent_history_igd=True,
            new_concurrent_history_analysis=False,
        ),
    )
    print(json.dumps(dict(new_searches=24, reused=48, failures=0, counts=counts), indent=2))


def source_commit():
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("prepare", "run", "report"), required=True)
    args = parser.parse_args()
    REPORT.mkdir(parents=True, exist_ok=True)
    if args.phase == "prepare":
        print(json.dumps(dict(reused_results=len(baseline()), new_searches=len(jobs()))))
    elif args.phase == "run":
        search()
        consolidate()
    else:
        consolidate()
