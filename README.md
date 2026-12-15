**Escopo ativo revisado em 15/12/2026, depois dos pilotos:** oito benchmarks, três algoritmos, Full × DSC, 1.440 execuções desativadas. A seleção da payoff usa distância mínima original normalizada; dimensão espectral é uma propriedade medida. Ver [método](docs/adaptive_dsc.md) e [relatório](reports/validation/adaptive_dsc/summary.md). As descrições anteriores abaixo permanecem como histórico quando divergirem do protocolo revisado.

# Spectral Simplicial Decomposition (DSE)

Reproducible experimental infrastructure for **Decomposição Simplicial em Espaço Espectral para Otimização com Muitos Objetivos**.

This repository prepares the scientific experiment. **The final campaign is disabled.** Only unit tests, recovered regression tests and small, isolated smoke runs are authorized at this stage.

```powershell
uv sync --frozen
uv run --frozen pytest
uv run --frozen ruff check src scripts tests
uv run --frozen python scripts/validate_environment.py
uv run --frozen python scripts/run_smoke_test.py
```

Python 3.12.15 is pinned in `.python-version`. All direct and transitive dependencies are locked in `uv.lock`; `requirements.lock.txt` is an additional hash-pinned export. The local `.venv` is never committed.

The active runner supports NSGA-II, NSGA-III, MOEA/D with Tchebycheff, and an explicit NBI adapter. DSE uses the recovered payoff Z-score/SVD conventions and the exact historical minimum-overlap cover search. MOLA has a conditional author-code adapter and separate pilots; it remains disabled in the final campaign. See [integration and reproduction](docs/mola_integration.md). Passing infrastructure checks does not certify the final scientific campaign.

Eleven instance specifications are in `configs/problems`. All have eight objectives: DTLZ2, DTLZ5, DTLZ6, DTLZ7, WFG3, WFG4, MaF6, MaF8, MaF9, MaF13 and the historical three-variable turning RSM. The active study uses the ten synthetic instances; turning remains registered but temporarily inactive. Synthetic payoffs and metric references are frozen, with four empirical-reference limitations still requiring scientific review.

The industrial CCD, personal proposal, complete historical results and local environment reports are deliberately excluded from Git. Industrial tests skip explicitly when the local data are unavailable. The source snapshot remains intact under `archive/legacy`; no historical result is relabelled as a new run.

See [methodology](docs/methodology.md), [protocol](docs/experimental_protocol.md), [historical audit](docs/historical_audit.md), [reproduction](docs/reproducibility.md), [architecture](docs/architecture.md), and [third-party sources](docs/third_party.md).

No project LICENSE has been selected. Obtain the owner's license decision before redistribution; upstream terms remain applicable.

The DTLZ7/WFG4 extension and explicit migration of the nine previous frozen payoffs are documented in [benchmark extension validation](reports/validation/benchmark_extension/summary.md). The campaign remains disabled.

The active study now contains ten synthetic benchmarks; turning remains registered but temporarily inactive. Fixed reference artifacts and metric parameters are documented in [references and metrics](reports/validation/references_and_metrics/summary.md). Some references are explicitly empirical approximations; campaign readiness remains gated.

Full and DSE each have 50,000 complete-vector evaluations available exclusively for optimization. Preparation, frozen-anchor verification and postprocessing have separate physical counters and timings. Shared payoff costs are retained once per instance, without amortization. See [optimization budget validation](reports/validation/optimization_budget/summary.md). Equality of optimization budgets does not imply equal total computational cost.
