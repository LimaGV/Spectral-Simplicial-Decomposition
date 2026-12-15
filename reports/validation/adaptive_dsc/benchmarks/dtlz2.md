# DTLZ2 — payoff e decomposição adaptativa

Ótimos individuais e eficiência global: True. A certificação é analítica por família, com conferência de domínio/valor; não se usa não dominância amostral como prova global.

Distância mínima original normalizada: 1.41421356237; âncoras distintas: 8 (tolerância 1e-10).

Certificado maximin: {"upper_bound": 1.4142135623730951, "proof": "positive unit sphere diameter sqrt(2), attained by the eight axes", "scope": "all globally efficient individual minima"}.

## Payoff anterior

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6.123233996e-17 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | 6.123233996e-17 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 4 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 5 | 6.123233996e-17 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 6 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 7 | 6.123233996e-17 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 8 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Nova payoff

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6.123233996e-17 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | 6.123233996e-17 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| 4 | 6.123233996e-17 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| 5 | 6.123233996e-17 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| 6 | 6.123233996e-17 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| 7 | 6.123233996e-17 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| 8 | 6.123233996e-17 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |

## Âncoras e certificados

- f1: X=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.
- f2: X=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.
- f3: X=[0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.
- f4: X=[0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.
- f5: X=[0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.
- f6: X=[0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.
- f7: X=[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.
- f8: X=[0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]; mínimo=0; g>=0; zero-distance nonnegative sphere has squared norm=1.

Valores singulares: `[3.0237157840738185, 3.023715784073818, 3.023715784073818, 3.023715784073818, 3.023715784073818, 3.0237157840738176, 3.0237157840738167, 2.0667102290889614e-16]`. Entropia espectral H=1.94591014906; exp(H)=7; d=7.

Grupos (índices zero-based): `[[0, 1, 2, 3, 4, 5, 6, 7]]`; sobreposição máxima=0; menor aresta projetada=4.2761798706.

Justificativa: d=m-1: one group; no decomposition. Coincidências originais não são separadas artificialmente.

Normalização fixa: `{"ideal": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], "nadir": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]}`. Referência aproximada: False.

Custos compartilhados de preparação: `{"ledger": {"limit": 4096, "evaluations": 64, "individual_functions": 512, "gradients": 0, "solver_calls": 0, "cpu_seconds": 0.015625, "ceiling": null, "phases": {"efficient_anchor_candidate_verification": 64}}, "cpu_seconds": 0.015625, "wall_seconds": 0.009490300002653385, "geometry": {"cpu_seconds": 0.0, "wall_seconds": 0.0003440000000409782}, "optimizer_queries": 0, "indicator_queries": 0, "shared_allocation": "once_per_benchmark_separate_not_amortized"}`. A construção independente da referência DTLZ1 tem recibo separado em dtlz1_validation.json.
