# DTLZ1 — payoff e decomposição adaptativa

Ótimos individuais e eficiência global: True. A certificação é analítica por família, com conferência de domínio/valor; não se usa não dominância amostral como prova global.

Distância mínima original normalizada: 1.41421356237; âncoras distintas: 8 (tolerância 1e-10).

Certificado maximin: {"upper_bound": 1.4142135623730951, "proof": "simplex diameter sqrt(2), attained by all eight vertices; face minimizers cannot exceed it", "scope": "all globally efficient individual minima"}.

## Payoff anterior

Não havia payoff anterior: benchmark incluído nesta revisão.

## Nova payoff

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 0.5 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2 | 0.5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | 0 | 0 | 0 | 0.5 | 0 | 0 | 0 | 0 |
| 4 | 0 | 0 | 0.5 | 0 | 0 | 0 | 0 | 0 |
| 5 | 0 | 0 | 0 | 0 | 0 | 0.5 | 0 | 0 |
| 6 | 0 | 0 | 0 | 0 | 0.5 | 0 | 0 | 0 |
| 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.5 |
| 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0.5 | 0 |

## Âncoras e certificados

- f1: X=[1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.
- f2: X=[1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.
- f3: X=[1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.
- f4: X=[1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.
- f5: X=[1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.
- f6: X=[1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.
- f7: X=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.
- f8: X=[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance simplex has constant sum=1/2.

Valores singulares: `[3.0237157840738185, 3.023715784073818, 3.023715784073818, 3.023715784073818, 3.023715784073818, 3.0237157840738176, 3.0237157840738167, 2.0667102290889614e-16]`. Entropia espectral H=1.94591014906; exp(H)=7; d=7.

Grupos (índices zero-based): `[[0, 1, 2, 3, 4, 5, 6, 7]]`; sobreposição máxima=0; menor aresta projetada=4.2761798706.

Justificativa: d=m-1: one group; no decomposition. Coincidências originais não são separadas artificialmente.

Normalização fixa: `{"ideal": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], "nadir": [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]}`. Referência aproximada: False.

Custos compartilhados de preparação: `{"ledger": {"limit": 4096, "evaluations": 64, "individual_functions": 512, "gradients": 0, "solver_calls": 0, "cpu_seconds": 0.0, "ceiling": null, "phases": {"efficient_anchor_candidate_verification": 64}}, "cpu_seconds": 0.0, "wall_seconds": 0.017868300001282478, "geometry": {"cpu_seconds": 0.0, "wall_seconds": 0.00901270000031218}, "optimizer_queries": 0, "indicator_queries": 0, "shared_allocation": "once_per_benchmark_separate_not_amortized"}`. A construção independente da referência DTLZ1 tem recibo separado em dtlz1_validation.json.
