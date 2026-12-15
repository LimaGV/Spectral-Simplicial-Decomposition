"""Attach validation receipts to the prepared study without any model queries."""

import json
import hashlib
from xml.etree import ElementTree

import yaml

from dse.adaptive_dsc import ACTIVE, ALGORITHMS, distinct_anchors, minimum_distance
from dse.checkpoint import atomic_json, fingerprint
from dse.environment import ROOT

REPORT = ROOT / "reports/validation/adaptive_dsc"


def main():
    junit = REPORT / "tests.xml"
    if not junit.exists():
        junit = REPORT / "raw/tests.xml"
    suites = ElementTree.parse(junit).getroot()
    cases = suites.findall(".//testcase")
    failures = sum(bool(c.findall("failure") or c.findall("error")) for c in cases)
    skipped = sum(bool(c.findall("skipped")) for c in cases)
    assert cases and failures == 0
    receipts = [
        json.loads(p.read_text())
        for p in sorted((REPORT / "raw/trajectory_receipts").glob("*.json"))
    ]
    assert len(receipts) == 9 and all(
        r["arrays_equal"] and not r["compute_metrics"] and not r["performance_pilot"]
        for r in receipts
    )
    assert {(r["problem"], r["algorithm"]) for r in receipts} == {
        (n, a) for n in ("dtlz1", "dtlz2", "wfg4") for a in ALGORITHMS
    }
    atomic_json(
        REPORT / "trajectory_identity.json",
        dict(
            status="PASSED",
            pairs=9,
            seed=2026121599,
            scope="software identity tests; 96 queries per condition, population 48; metrics disabled; not performance evidence",
            latest_test_pass_optimization_queries=sum(
                r["actual_optimization_queries"] for r in receipts
            ),
            latest_test_pass_anchor_verification_queries=sum(
                r["anchor_verification_queries"] for r in receipts
            ),
            cases=receipts,
        ),
    )
    preservation = json.loads((REPORT / "preservation.json").read_text())
    assert preservation["preserved"] and preservation["results_final_entries"] == 0
    previous = json.loads((REPORT / "previous_active_configs.json").read_text())
    old_protocol = yaml.safe_load(previous["experiment.yaml"])
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    assert (
        protocol["new_seeds"] == old_protocol["new_seeds"] and len(set(protocol["new_seeds"])) == 30
    )
    assert protocol["campaign_enabled"] is False and protocol["planned_runs"] == 1440
    assert protocol["active_instances"] == list(ACTIVE)
    readiness_path = ROOT / "configs/readiness.json"
    readiness = json.loads(readiness_path.read_text())
    readiness["blockers"] = [
        r for r in readiness["blockers"] if not r.startswith("adaptive DSC preparation")
    ]
    readiness.update(
        ready=False,
        campaign_enabled=False,
        preparation_validation="eight frozen certified payoffs; nine trajectory identity tests passed",
        validation_report="reports/validation/adaptive_dsc/summary.md",
    )
    atomic_json(readiness_path, readiness)
    attempts = json.loads((REPORT / "preparation_attempts.json").read_text())
    preparation = json.loads((REPORT / "preparation_manifest.json").read_text())
    costs = dict(
        accepted_shared_payoff_model_queries=preparation["shared_payoff_preparation_queries"],
        accepted_independent_reference_and_function_validation_model_queries=preparation[
            "independent_reference_and_validation_costs"
        ]["ledger"]["evaluations"],
        interrupted_development_attempts_original_model_queries=attempts[
            "additional_original_model_queries_not_in_final_artifact_costs"
        ],
        external_oracle_model_queries=163,
        timing_scope="payoff CPU/wall covers candidate generation, verification and spectral/cover selection; command startup and reference loading excluded",
        reference_timing_scope="Python parent CPU only, Java compiler/oracle child CPU unmeasured; measured wall includes children",
        test_queries_scope="software tests separate from scientific preparation and campaign; latest identity pass receipt is not whole-suite query total",
    )
    costs["scientific_preparation_original_model_queries_including_interrupted_attempts"] = sum(
        costs[k]
        for k in (
            "accepted_shared_payoff_model_queries",
            "accepted_independent_reference_and_function_validation_model_queries",
            "interrupted_development_attempts_original_model_queries",
        )
    )
    atomic_json(REPORT / "preparation_costs.json", costs)
    details = json.loads((REPORT / "benchmark_details.json").read_text())
    for name, row in details.items():
        prior = ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json"
        if prior.exists():
            previous_record = json.loads(prior.read_text())
            old = previous_record["selected"]
            row.update(
                old_minimum_original_distance=minimum_distance(
                    old["payoff"], **row["normalization"]
                ),
                old_distinct_anchors=distinct_anchors(old["payoff"]),
                old_geometry=old["geometry"],
            )
    atomic_json(REPORT / "benchmark_details.json", details)
    manifest = dict(
        date="2026-12-15",
        status="VALIDATED_PREPARATION_CAMPAIGN_BLOCKED",
        base_commit="566da00",
        tests=dict(
            total=len(cases),
            passed=len(cases) - skipped,
            skipped=skipped,
            failures=failures,
            junit="raw/tests.xml",
        ),
        trajectory_pairs_identical=9,
        benchmarks_prepared=len(ACTIVE),
        new_performance_pilots=0,
        campaign_runs=0,
        campaign_enabled=False,
        planned_runs=1440,
        planned_optimization_queries=72000000,
        seeds_unchanged=True,
        seeds_sha256=fingerprint(protocol["new_seeds"]),
        historical_files_preserved=preservation["files"],
        results_final_entries=0,
        main_merge_performed=False,
        preparation_costs=costs,
        archive_compatibility="strict old-source loading rejects stale records; explicit pinned current-source copies preserve payload and original cost",
        scope_limits=[
            "DTLZ5/WFG3 empirical reference completeness and nadir unapproved",
            "MaF9 maximin proof stated for certified Pareto-edge family; no unsupported universal optimizer claim",
            "a short trajectory identity test is not a performance pilot",
        ],
    )
    atomic_json(REPORT / "validation_manifest.json", manifest)
    summary = REPORT / "summary.md"
    text = summary.read_text(encoding="utf-8").split("\n## Validação final\n")[0]
    text += f"\n## Validação final\n\n{manifest['tests']['passed']} testes aprovados, {skipped} excluídos conforme escopo, zero falhas. Os nove pares de identidade Full/DSC passaram com população 48, 96 consultas por condição e métricas desativadas: DTLZ1/2 e WFG4 × NSGA-II/III e MOEA/D. [Recibos e hashes](trajectory_identity.json).\n\n"
    text += f"Os {preservation['files']} arquivos históricos protegidos mantiveram os mesmos hashes; `results/final` continua vazio. As 30 sementes definitivas foram preservadas na mesma ordem. [Preservação](preservation.json).\n\n"
    text += f"As payoffs aceitas custaram {costs['accepted_shared_payoff_model_queries']} consultas; a referência/validação DTLZ1 aceita, {costs['accepted_independent_reference_and_function_validation_model_queries']}. Duas tentativas de desenvolvimento interrompidas consumiram mais {costs['interrupted_development_attempts_original_model_queries']} consultas, registradas separadamente. Total de preparação científica no modelo original: {costs['scientific_preparation_original_model_queries_including_interrupted_attempts']}; oracle externo: 163 consultas. Esses totais não incluem as consultas dos testes de software. CPU indisponível não foi substituído por zero. [Custos e escopos](preparation_costs.json), [tentativas](preparation_attempts.json).\n\n"
    text += "A inclusão do DTLZ1 altera a identidade do módulo de registro, sem modificar os problemas anteriores. Artefatos antigos continuam intactos: o carregamento estrito rejeita sua identidade antiga; uma migração explícita com hashes fixados cria cópias para validação histórica, sem selecionar novamente nem mudar matrizes, grupos ou custos. [Manifesto](validation_manifest.json).\n"
    summary.write_text(text, encoding="utf-8", newline="\n")
    raw = REPORT / "raw"
    raw.mkdir(exist_ok=True)
    for path in (REPORT / "tests.xml", REPORT / "tests_before_metadata.xml"):
        if path.exists():
            destination = raw / path.name
            if destination.exists() and destination.read_bytes() != path.read_bytes():
                digest = hashlib.sha256(destination.read_bytes()).hexdigest()[:12]
                backup = destination.with_name(f"{destination.stem}-previous-{digest}.xml")
                if not backup.exists():
                    backup.write_bytes(destination.read_bytes())
            path.replace(destination)
    print(json.dumps(manifest["tests"], indent=2))


if __name__ == "__main__":
    main()
