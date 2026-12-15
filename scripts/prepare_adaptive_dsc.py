"""Validate and freeze the adaptive DSC design without performance pilots."""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import subprocess
from time import perf_counter, process_time

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from dse.adaptive_dsc import ACTIVE, POLICY, DEFAULT_STORE, prepare, freeze, load  # noqa: E402
from dse.budget import Ledger  # noqa: E402
from dse.checkpoint import atomic_json, fingerprint  # noqa: E402
from dse.dtlz1_validation import objective_oracle, reference_front  # noqa: E402
from dse.environment import ROOT  # noqa: E402
from dse.metrics import indicators, normalize  # noqa: E402
from dse.problems import make_problem  # noqa: E402
from dse.reference_store import freeze as freeze_reference, load_reference  # noqa: E402

REPORT = ROOT / "reports/validation/adaptive_dsc"


def spec(name):
    return yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in r.items()}
            for r in rows
        )


def validate_dtlz1(external=True):
    prior = REPORT / "dtlz1_validation.json"
    if prior.is_file():
        record, _ = load_reference("dtlz1", spec("dtlz1"))
        existing = json.loads(prior.read_text())
        assert existing["reference_id"] == record["reference_id"]
        return existing
    start, cpu = perf_counter(), process_time()
    raw = REPORT / "raw/dtlz1"
    raw.mkdir(parents=True, exist_ok=True)
    problem = make_problem(spec("dtlz1"))
    f, x = reference_front()
    rng = np.random.default_rng(2026121517)
    probes = np.vstack([np.zeros(12), np.ones(12), np.full(12, 0.5), rng.random((128, 12)), x[:32]])
    ledger = Ledger(len(x) + len(probes))
    actual = ledger.evaluate(problem, probes, "dtlz1_function_validation")[0]
    independent = objective_oracle(probes)
    np.testing.assert_allclose(actual, independent, atol=2e-10, rtol=2e-12)
    realization = ledger.evaluate(problem, x, "independent_reference_realizability")[0]
    np.testing.assert_allclose(realization, f, atol=2e-14, rtol=2e-13)
    np.testing.assert_allclose(f.sum(axis=1), 0.5, atol=1e-14, rtol=0)
    assert np.all((x >= 0) & (x <= 1)) and np.all(x[:, 7:] == 0.5)
    external_result = dict(executed=False)
    fixture = ROOT / "tests/fixtures/dtlz1_moea_5_1.json"
    if external:
        cache = ROOT / ".cache/maf-validation"
        sdk = cache / "jdk/jdk-21.0.13.1+2/bin"
        lib = cache / "MOEAFramework-5.1/lib"
        classes = ROOT / ".cache/adaptive-dsc-java"
        classes.mkdir(parents=True, exist_ok=True)
        np.savetxt(raw / "inputs.csv", probes, delimiter=",", fmt="%.17g")
        subprocess.run(
            [
                str(sdk / "javac.exe"),
                "-cp",
                str(lib / "*"),
                "-d",
                str(classes),
                str(ROOT / "scripts/java/DTLZ1Oracle.java"),
            ],
            check=True,
        )
        subprocess.run(
            [
                str(sdk / "java.exe"),
                "-cp",
                str(classes) + os.pathsep + str(lib / "*"),
                "DTLZ1Oracle",
                str(raw / "inputs.csv"),
                str(raw / "outputs.csv"),
            ],
            check=True,
        )
        moea = np.loadtxt(raw / "outputs.csv", delimiter=",")
        np.testing.assert_allclose(actual, moea, atol=2e-10, rtol=2e-12)
        external_result = dict(
            executed=True,
            source="MOEA Framework 5.1 DTLZ1(12,8)",
            jar_sha256=hashlib.sha256((lib / "MOEAFramework-5.1.jar").read_bytes()).hexdigest(),
            points=len(probes),
            maximum_absolute_difference=float(np.max(abs(actual - moea))),
            separate_external_model_evaluations=len(probes),
        )
        atomic_json(fixture, dict(**external_result, X=probes.tolist(), F=moea.tolist()))
    elif fixture.is_file():
        cached = json.loads(fixture.read_text())
        np.testing.assert_allclose(
            objective_oracle(cached["X"]), cached["F"], atol=2e-10, rtol=2e-12
        )
        external_result = dict(
            executed=False, cached_fixture_verified=True, points=len(cached["X"])
        )
    normalized = normalize(0.5 * np.eye(8), np.zeros(8), np.full(8, 0.5))
    np.testing.assert_array_equal(normalized, np.eye(8))
    measured = indicators(
        0.5 * np.eye(8), 0.5 * np.eye(8), np.zeros(8), np.full(8, 0.5), np.full(8, 1.1)
    )
    assert measured["igd_plus"] == 0.0
    expected_hv = 1.1**8 - 1.0
    np.testing.assert_allclose(measured["hypervolume"], expected_hv, atol=2e-14, rtol=2e-14)
    center = indicators(
        np.full((1, 8), 1 / 16), 0.5 * np.eye(8), np.zeros(8), np.full(8, 0.5), np.full(8, 1.1)
    )
    np.testing.assert_allclose(center["igd_plus"], np.sqrt(7) / 8, atol=1e-14)
    np.testing.assert_allclose(center["hypervolume"], (0.975) ** 8, atol=1e-14)
    data = raw / "independent_reference.npz"
    np.savez_compressed(data, F=f, X=x)
    parameters = dict(
        ideal=[0.0] * 8,
        nadir=[0.5] * 8,
        FU=[0.0] * 8,
        FN=[0.5] * 8,
        hv_reference_normalized=[1.1] * 8,
        hv_reference_raw=[0.55] * 8,
    )
    costs = dict(
        ledger=ledger.summary(),
        external_model=external_result,
        cpu_seconds=process_time() - cpu,
        wall_seconds=perf_counter() - start,
    )
    evidence = dict(
        reference_type="independent_analytic_simplex_sample",
        analytic_front_description_complete=True,
        nadir_status="analytic_exact",
        complete_finite_front=False,
        point_source="fixed exponential simplex sample plus all vertices and 15 interior points per edge",
        generator_seed=2026121516,
        independent_of_payoffs_and_optimizers=True,
        maximum_realizability_residual=float(np.max(abs(realization - f))),
        finite_sampling_limitation="IGD+ targets this fixed finite sample, not a continuous integral",
    )
    reference = freeze_reference(
        REPORT / "frozen_references", "dtlz1", spec("dtlz1"), data, parameters, evidence, costs
    )
    status = dict(
        status="VALIDATED",
        objectives=8,
        variables=12,
        distance_variables=5,
        function_cases=len(probes),
        reference_points=len(f),
        costs=costs,
        scalar_oracle_maximum_absolute_difference=float(np.max(abs(actual - independent))),
        external_oracle=external_result,
        metric_checks=dict(
            axes_igd_plus=measured["igd_plus"],
            axes_hv=measured["hypervolume"],
            axes_hv_analytic=expected_hv,
            center_igd_plus=center["igd_plus"],
            center_hv=center["hypervolume"],
        ),
        reference_id=reference["reference_id"],
        reference_record_sha256=reference["record_sha256"],
    )
    # Standard public fallback has a stable record.json alongside the content address.
    atomic_json(REPORT / "frozen_references/dtlz1/record.json", reference)
    atomic_json(REPORT / "dtlz1_validation.json", status)
    return status


def matrix_table(matrix):
    if matrix is None:
        return "Não havia payoff anterior: benchmark incluído nesta revisão."
    rows = ["| Âncora | " + " | ".join(f"f{i + 1}" for i in range(8)) + " |", "|---|" + "---:|" * 8]
    rows += [
        f"| {i + 1} | " + " | ".join(f"{v:.10g}" for v in r) + " |" for i, r in enumerate(matrix)
    ]
    return "\n".join(rows)


def build_reports(records, candidates, validation):
    details, rows = {}, []
    out = REPORT / "benchmarks"
    out.mkdir(exist_ok=True)
    for name, record in records.items():
        selected, g = record["selected"], record["selected"]["geometry"]
        prior_path = ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json"
        old = json.loads(prior_path.read_text()) if prior_path.exists() else None
        if old:
            assert (
                fingerprint({k: v for k, v in old.items() if k != "record_sha256"})
                == old["record_sha256"]
            )
        reference, _ = load_reference(name, spec(name))
        row = dict(
            problem=name,
            minimum_original_distance=selected["minimum_original_distance"],
            distinct_anchors=selected["distinct_anchors"],
            singular_values=g["singular"],
            spectral_entropy=g["entropy"],
            effective_dimension=g["effective_rank"],
            d=g["dimension"],
            groups=g["groups"],
            n_groups=g["n_groups"],
            maximum_overlap=g["maximum_overlap"],
            minimum_projected_group_edge=g["minimum_edge"],
            decomposed=g["decomposed"],
            preparation_queries=record["costs"]["ledger"]["evaluations"],
            preparation_cpu_seconds=record["costs"]["cpu_seconds"],
            preparation_wall_seconds=record["costs"]["wall_seconds"],
            all_anchors_globally_optimal_and_efficient=all(
                a["accepted"] for a in selected["anchors"]
            ),
            old_record_sha256=old["record_sha256"] if old else None,
            new_record_sha256=record["record_sha256"],
            reference_approximate=not reference["evidence"]["analytic_front_description_complete"],
            maximin_certificate_scope=record["maximin_certificate"]["scope"],
        )
        rows.append(row)
        details[name] = dict(
            **row,
            old_payoff=old["selected"]["payoff"] if old else None,
            new_payoff=selected["payoff"],
            selected_anchors=selected["anchor_x"],
            certificates=selected["anchors"],
            normalization=record["normalization"],
            maximin_certificate=record["maximin_certificate"],
            costs=record["costs"],
        )
        text = f"# {name.upper()} — payoff e decomposição adaptativa\n\n"
        text += f"Ótimos individuais e eficiência global: {row['all_anchors_globally_optimal_and_efficient']}. A certificação é analítica por família, com conferência de domínio/valor; não se usa não dominância amostral como prova global.\n\n"
        text += f"Distância mínima original normalizada: {row['minimum_original_distance']:.12g}; âncoras distintas: {row['distinct_anchors']} (tolerância 1e-10).\n\n"
        text += f"Certificado maximin: {json.dumps(record['maximin_certificate'], ensure_ascii=False)}.\n\n"
        text += (
            "## Payoff anterior\n\n"
            + matrix_table(details[name]["old_payoff"])
            + "\n\n## Nova payoff\n\n"
            + matrix_table(selected["payoff"])
        )
        text += "\n\n## Âncoras e certificados\n\n"
        for i, (x, anchor) in enumerate(
            zip(selected["anchor_x"], selected["anchors"], strict=True)
        ):
            text += f"- f{i + 1}: X={json.dumps(x)}; mínimo={anchor['lower_bound']:.12g}; {anchor['proof']}.\n"
        text += f"\nValores singulares: `{json.dumps(g['singular'])}`. Entropia espectral H={g['entropy']:.12g}; exp(H)={g['effective_rank']:.12g}; d={g['dimension']}.\n\n"
        text += f"Grupos (índices zero-based): `{json.dumps(g['groups'])}`; sobreposição máxima={g['maximum_overlap']:.12g}; menor aresta projetada={g['minimum_edge']:.12g}.\n\n"
        text += f"Justificativa: {g['reason']}. Coincidências originais não são separadas artificialmente.\n\n"
        text += f"Normalização fixa: `{json.dumps(record['normalization'])}`. Referência aproximada: {row['reference_approximate']}.\n\n"
        text += f"Custos compartilhados de preparação: `{json.dumps(record['costs'])}`. A construção independente da referência DTLZ1 tem recibo separado em dtlz1_validation.json.\n"
        (out / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
    atomic_json(REPORT / "benchmark_details.json", details)
    write_csv(REPORT / "payoff_summary.csv", rows)
    write_csv(REPORT / "candidate_audit.csv", candidates)
    header = "# DSC adaptativo — relatório consolidado de preparação\n\nRevisão de 15/12/2026, posterior aos 115 pilotos concluídos no commit `566da00`. Esta etapa não executa pilotos de desempenho nem campanha definitiva. As métricas desses pilotos não entram na seleção das payoffs.\n\n"
    header += "| Benchmark | Distância mínima original | Distintas | d | Grupos | Sobreposição | Menor aresta projetada |\n|---|---:|---:|---:|---:|---:|---:|\n"
    for r in rows:
        header += f"| [{r['problem'].upper()}](benchmarks/{r['problem']}.md) | {r['minimum_original_distance']:.9g} | {r['distinct_anchors']} | {r['d']} | {r['n_groups']} | {r['maximum_overlap']:.9g} | {r['minimum_projected_group_edge']:.9g} |\n"
    header += "\nA payoff é escolhida pela distância mínima entre âncoras nos oito objetivos com escalas fixas, antes de Z-score/SVD. Dimensão, sobreposição e indicadores de otimizadores não decidem a payoff. Distância original zero pode coexistir com arestas positivas nos grupos: rótulos coincidentes ficam em grupos diferentes, sem deslocamento dos pontos.\n\n"
    header += "DTLZ5 e WFG3 têm sete ótimos eficientes coincidentes. MaF13 tem cinco objetivos idênticos e um ótimo compartilhado único; o desempate documentado produz três vetores distintos e mantém a coincidência adicional do primeiro objetivo. A auditoria de alternativas inclui uma payoff com quatro vetores distintos; ambas têm valor maximin zero. Nenhuma preferência por d menor foi aplicada. MaF9 é ótimo na família canônica de mínimos sobre as arestas Pareto; esse alcance é explícito.\n\n"
    header += f"DTLZ1: {validation['function_cases']} casos funcionais, {validation['reference_points']} pontos independentes, referência analítica simplex, oracle escalar e MOEA Framework 5.1, normalização fixa [0,1/2]. IGD+ e HV conferidos contra identidades analíticas. [Recibo](dtlz1_validation.json).\n\n"
    header += "Planejamento: **1.440 execuções desativadas e 72.000.000 avaliações de otimização**, 30 sementes preservadas, Full × DSC, três algoritmos, população 48. [Manifesto](campaign_plan.csv). Preparação e pós-processamento têm custos separados.\n\n"
    header += "DTLZ5 e WFG3 continuam com referências empíricas de completude/nadir não certificadas. A seleção de âncoras eficientes não remove esses bloqueios métricos. `campaign_enabled: false`; nenhum merge na main; resultados históricos preservados. [Método e desempate](../../../docs/adaptive_dsc.md), [detalhes completos](benchmark_details.json), [candidatas](candidate_audit.csv).\n"
    (REPORT / "summary.md").write_text(header, encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--use-cached-external-oracle", action="store_true")
    args = parser.parse_args()
    REPORT.mkdir(parents=True, exist_ok=True)
    validation = validate_dtlz1(not args.use_cached_external_oracle)
    audit_path = REPORT / "candidate_audit.csv"
    if audit_path.is_file():
        with audit_path.open(newline="", encoding="utf-8") as stream:
            public_candidates = list(csv.DictReader(stream))
    else:
        public_candidates = []
    records, candidates = {}, []
    for name in ACTIVE:
        reference, _ = load_reference(name, spec(name))
        pointer = ROOT / DEFAULT_STORE / name / "active.json"
        if pointer.exists():
            record = load(ROOT / DEFAULT_STORE, name, spec(name))
            raw = REPORT / f"raw/{name}_preparation.json"
            if raw.is_file():
                result = json.loads(raw.read_text())
            else:
                # A clean public clone has frozen artifacts and the certified
                # audit summary; it must not rerun models to rebuild reports.
                cached = [r for r in public_candidates if r["problem"] == name]
                if not cached:
                    raise FileNotFoundError(f"Missing public candidate audit for {name}")
                result = {
                    "candidates": [
                        dict(
                            origin=r["origin"],
                            tie_order=int(r["tie_order"]),
                            anchors=[{"accepted": r["certified"] == "True"}] * 8,
                            minimum_original_distance=float(r["minimum_original_distance"]),
                            distinct_anchors=int(r["distinct_anchors"]),
                        )
                        for r in cached
                    ]
                }
        else:
            result = prepare(name, make_problem(spec(name)), reference["ideal"], reference["nadir"])
            atomic_json(REPORT / f"raw/{name}_preparation.json", result)
            if result["status"] != "SELECTED":
                raise ArithmeticError(
                    f"{name}: geometry impossible; see raw preparation; no altered anchors"
                )
            record = freeze(ROOT / DEFAULT_STORE, name, spec(name), result, reference)
        records[name] = record
        for row in result["candidates"]:
            candidates.append(
                dict(
                    problem=name,
                    origin=row["origin"],
                    tie_order=row["tie_order"],
                    certified=all(a["accepted"] for a in row["anchors"]),
                    minimum_original_distance=row.get("minimum_original_distance"),
                    distinct_anchors=row["distinct_anchors"],
                    selected=row["origin"] == record["selected"]["origin"],
                )
            )
        g = record["selected"]["geometry"]
        print(
            f"{name}: d={g['dimension']} groups={g['n_groups']} overlap={g['maximum_overlap']:.9g} min_original={record['selected']['minimum_original_distance']:.9g}",
            flush=True,
        )
    plan_spec = importlib.util.spec_from_file_location(
        "adaptive_campaign_planner", ROOT / "scripts/plan_campaign.py"
    )
    planner = importlib.util.module_from_spec(plan_spec)
    plan_spec.loader.exec_module(planner)
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    jobs = planner.campaign_rows(protocol)
    assert (
        len(jobs) == 1440
        and sum(r["budget"] for r in jobs) == 72000000
        and all(not r["enabled"] for r in jobs)
    )
    write_csv(REPORT / "campaign_plan.csv", jobs)
    build_reports(records, candidates, validation)
    atomic_json(
        REPORT / "preparation_manifest.json",
        dict(
            date="2026-12-15",
            base_commit="566da00",
            policy=POLICY,
            revised_after_pilots=True,
            preceding_pilots=115,
            active_instances=list(ACTIVE),
            campaign_enabled=False,
            new_performance_pilots=0,
            optimization_campaign_queries=0,
            planned_runs=1440,
            planned_optimization_queries=72000000,
            primary_objectives=8,
            shared_payoff_preparation_queries=sum(
                r["costs"]["ledger"]["evaluations"] for r in records.values()
            ),
            independent_reference_and_validation_costs=validation["costs"],
            selected_record_hashes={n: r["record_sha256"] for n, r in records.items()},
        ),
    )


if __name__ == "__main__":
    main()
