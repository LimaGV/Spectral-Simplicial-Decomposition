# Protocolo ativo — DSC adaptativo (revisão de 15/12/2026)

Esta revisão ocorreu depois dos 115 pilotos concluídos no commit `566da00`. Não é uma seleção de escopo anterior aos pilotos. O delineamento e os desempates estão em [DSC adaptativo](adaptive_dsc.md); resultados, certificados e custos estão no [relatório consolidado](../reports/validation/adaptive_dsc/summary.md).

Escopo: DTLZ1 (M=8, k=5, n=12), DTLZ2, DTLZ5, WFG3, WFG4, MaF8, MaF9, MaF13. DTLZ6/7, MaF6 e torneamento ficam fora da campanha, com implementações, configurações, dados e resultados anteriores preservados. MOLA e NBI permanecem no repositório, desativados neste escopo.

A payoff maximiza a menor distância entre âncoras individualmente ótimas e globalmente Pareto eficientes, nos oito objetivos com normalização fixa por benchmark. A escolha precede Z-score/SVD, sem consultar dimensão, sobreposição, IGD+ ou HV. Coincidências inevitáveis são mantidas e têm desempate determinístico documentado. A dimensão espectral é medida; d=7 implica um único grupo com todos os objetivos. Para d<7 vale o seletor simplicial histórico: cobertura robusta, menor sobreposição, menor número de grupos, maior menor aresta.

São 1.440 execuções desativadas: 8 benchmarks × 3 algoritmos (NSGA-II, NSGA-III, MOEA/D-Tchebicheff) × Full/DSC × 30 sementes definitivas já estabelecidas. População 48; 50.000 avaliações vetoriais exclusivas de otimização por execução, incluindo inicialização; total planejado de 72 milhões. Custos de preparação, verificação e pós-processamento são separados, sem amortização implícita. IGD+ e HV são principais; spacing e entropia normalizada dos ganhos são complementares.

Nenhum novo piloto de desempenho ou campanha definitiva foi autorizado nesta revisão. Testes curtos de identidade das trajetórias usam sementes auxiliares e métricas desativadas. `campaign_enabled: false`; referências aproximadas DTLZ5/WFG3 e registro do plano confirmatório continuam bloqueando a prontidão. O manifesto ativo é `reports/validation/adaptive_dsc/campaign_plan.csv`; os manifestos anteriores permanecem históricos.

## Protocolo anterior preservado como histórico

O texto abaixo descreve decisões de etapas anteriores. Não define o escopo ativo após 15/12/2026.

# Closed initial scientific protocol

**Não haverá ablações na campanha inicial.** No scientific campaign was launched during environment preparation.

The campaign is disabled in `configs/experiment.yaml` and `configs/readiness.json`. The CLI additionally requires `--allow-campaign`; this flag alone cannot bypass unresolved readiness blockers. Smoke mode is capped at 1,000 queries and cannot write to a `final` directory.

## Instances

| Problem | Objectives | Decision variables | Domain |
|---|---:|---:|---|
| DTLZ2 | 8 | 17 | [0,1]^17; k=10 |
| DTLZ5 | 8 | 17 | [0,1]^17; k=10 |
| DTLZ6 | 8 | 17 | [0,1]^17; k=10 |
| WFG3 | 8 | 24 | x_i in [0,2i]; k=14, l=10 |
| MaF6 | 8 | 17 | [0,1]^17 |
| MaF8 | 8 | 2 | [-10000,10000]^2 |
| MaF9 | 8 | 2 | same box; original excluded polygon regions |
| MaF13 | 8 | 5 | first two in [0,1]; remaining three in [-2,2] |
| Turning RSM | 8 | 3 | coded ball of radius 2^(3/4) |

Dimensions not specified in the task were made explicit using historical DTLZ k=10 and upstream MaF defaults; WFG uses k=2(m-1), l=10. They are preparation defaults, not claimed historical values for newly introduced benchmarks. Review and freeze these instance definitions before the campaign. Each independent YAML records bounds, constraints, directions and reference status.

Turning responses are T, MTTF, WR, Ra, Rt, Kp, ROI and OEE. T, MTTF, ROI and OEE are maximized; the others are minimized. OLS is fitted to the preserved 19-run coded CCD using the original ten quadratic features. The response definitions and coded ball are unchanged. No industrial observations are included in Git.

## Algorithms and conditions

Required: NSGA-II, NSGA-III, MOEA/D-Tchebycheff and NBI, each in Full and DSE. Both MOEA/D conditions use the same `Tchebicheff` implementation. This internal scalarization never constructs DSE groups. Full optimizes eight original objectives. DSE uses only the effective-rank ceiling dimension and the historical lexicographic minimum-overlap rule.

MOLA is conditional and disabled in the final campaign. A pinned author-Python adapter is available only for smoke/pilot validation, with original MATLAB source comparison, isolated seeds, evaluation limits and explicit integration patches. See [MOLA integration](mola_integration.md) and [the validation report](../reports/validation/mola/summary.md). The 1,820-job campaign plan is unchanged.

The prepared local campaign plan contains 1,820 **disabled** jobs: 1,800 stochastic jobs (10 active synthetic instances x 3 algorithms x 2 conditions x 30 seeds) and 20 deterministic NBI jobs. A seed is retained as provenance for each deterministic NBI job; it does not create stochastic replications. `configs/campaign_template.yaml` is a non-runnable-by-default example behind all readiness gates. Generating the matrix performs no objective evaluations.

For stochastic methods use exactly 30 newly generated seeds in `configs/experiment.yaml`, paired across conditions. The preparatory generator's fixed seed is 20261202. It checks disjointness against every historical CSV field with `seed` in its name and the historical pilot/final configuration. The local seed audit records the scanned values. Auxiliary direction/reference seeds are distinct roles, not extra campaign replicates. NBI is deterministic for a fixed lattice and initialization; duplicating it over 30 seeds must not be presented as independent stochastic evidence.

## Budget and timing

Each Full/DSE run has **50,000 complete eight-objective vector queries available exclusively for optimization**. Population initialization and every new model query used during search, including numerical derivatives/constraints, consume this cap. Shared/per-run preparation, frozen-anchor verification and final postprocessing do not reduce it. Matrix operations and SVD consume time, not function queries. Individual functions computed, gradient/Jacobian calls, solver invocations and model CPU time have independent counters.

The current implementation always computes the complete objective vector; it therefore charges eight individual function calculations per query, even for small groups. Cached full vectors avoid additional output re-evaluations. The original Ledger is reused in independent optimization and operational scopes. The full optimization budget is split among frozen groups by quotient/remainder so allocations sum exactly; early termination leaves explicit unused allocations. Evolutionary adapters truncate the final batch before evaluation; ordinary pymoo generation-based termination is not relied on to prevent overshoot.

Preparation CPU/wall, cumulative execution CPU/wall (including checkpoints and metrics), model CPU, phases and actual counts are recorded. The new campaign policy is `geometric-payoff-selection-v2`: a bounded deterministic preparation selects one payoff per instance by (spectral dimension, maximum overlap, group count, negative minimum edge), then freezes it for all algorithms and seeds. The inner DSE selector is unchanged. Historical smoke configurations retain `analytic-pareto-witness-v1` unless explicitly configured otherwise.

Selected records are prepared with `scripts/prepare_geometric_payoffs.py` and stored under `data/payoffs/geometric-payoff-selection-v2-dtlz7-wfg4`. Runtime verifies integrity and charges eight actual complete-vector anchor checks, then reuses the stored matrix and groups. Shared preparation queries and CPU/wall are recorded separately in every result, together with the hypothetical total if that whole cost were assigned to the run. Shared preparation is recorded once per instance, never charged again as new physical queries and never amortized across runs. Only optimization consumes the 50,000-query cap. Reference approximation and NBI scientific blockers still prevent the campaign. See the [payoff selection report](../reports/validation/benchmark_extension/payoff_selection_summary.md).

Independent reference preparation is outside individual optimizer budgets, with separate provenance; it must not use final-run populations to set its normalization.

NBI's finite lattice can finish below the ceiling; this is visible in the result. A common exactly consumed 50,000-query policy across all NBI cases is **not validated**. Numerical degeneracy is never hidden by another algorithm. The campaign cannot be released while that incompatibility remains unresolved.

## Indicators and inference

Primary indicators: IGD+ and HV on a fixed common normalization per instance. The active metric implementation uses **exact moocore HV** and records its estimator/reference vector. Large exact eight-dimensional HV calculations may be costly; no unlabelled approximation is substituted. The ten active synthetic instances share fixed frozen reference records and normalization. Four empirical-reference limitations retain the scientific readiness block. Original smoke references are preserved separately.

Diagnostics: Manhattan nearest-neighbor spacing (sample standard deviation; undefined for fewer than two points) and normalized Shannon entropy of objective gains. Gain G_j = clip((y_j-FN_j)/(FU_j-FN_j),0,1); p_j=G_j/sum G. Entropy is -sum(p log p)/log(m). Zero total gain gives zero. Coincident extremes contribute zero gain while retaining m in the denominator. Entropy measures balance of gains across responses, not spatial frontier diversity.

TOPSIS is exclusive to turning, initially with equal weights and fixed utopia/nadir range normalization. It must not rank algorithms across benchmarks. Current implementation exposes the metric; an applied decision table requires frozen physical references and is not yet produced.

Report counts, convergence/degeneracy, feasible/non-dominated solutions and missing indicators openly. Historical Wilcoxon/Holm analyses remain in the archive; they do not constitute a new analysis plan or new evidence under this protocol. A confirmatory inference plan should be frozen with final references before executing or inspecting the new campaign.

Turning is temporarily excluded from the active study and all current executions, while its general registration, configuration, data and frozen payoff are preserved. References and parameters for the ten synthetic instances are fixed by `frozen-synthetic-reference-v1`. Approximation limits for DTLZ5/6, WFG3 and MaF6 are explicit; shared-cost and NBI blockers remain. See [reference validation](../reports/validation/references_and_metrics/summary.md).

Full e DSE são comparados sob o mesmo orçamento de 50.000 avaliações vetoriais destinadas exclusivamente à otimização. Os custos de preparação e pós-processamento são registrados separadamente, permitindo avaliar o custo operacional adicional da decomposição sem reduzir a capacidade de busca dos algoritmos. Essa igualdade não declara igualdade de CPU, wall time ou custo computacional total.
