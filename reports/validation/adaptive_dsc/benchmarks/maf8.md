# MAF8 — payoff e decomposição adaptativa

Ótimos individuais e eficiência global: True. A certificação é analítica por família, com conferência de domínio/valor; não se usa não dominância amostral como prova global.

Distância mínima original normalizada: 0.780361288065; âncoras distintas: 8 (tolerância 1e-10).

Certificado maximin: {"upper_bound": 0.7803612880645129, "proof": "unique individual minimizers; no alternative anchor decisions", "scope": "all globally efficient individual minima"}.

## Payoff anterior

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 |
| 2 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 |
| 3 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 |
| 4 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 |
| 5 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 |
| 6 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 |
| 7 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 |
| 8 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 |

## Nova payoff

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 |
| 2 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 |
| 3 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 |
| 4 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 |
| 5 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 | 1.847759065 |
| 6 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 | 1.414213562 |
| 7 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 | 0.7653668647 |
| 8 | 0.7653668647 | 1.414213562 | 1.847759065 | 2 | 1.847759065 | 1.414213562 | 0.7653668647 | 0 |

## Âncoras e certificados

- f1: X=[0.7071067811865476, 0.7071067811865476]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.
- f2: X=[1.0, 0.0]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.
- f3: X=[0.7071067811865476, -0.7071067811865476]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.
- f4: X=[6.123233995736766e-17, -1.0]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.
- f5: X=[-0.7071067811865475, -0.7071067811865476]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.
- f6: X=[-1.0, -1.2246467991473532e-16]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.
- f7: X=[-0.7071067811865477, 0.7071067811865475]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.
- f8: X=[-1.8369701987210297e-16, 1.0]; mínimo=0; nonnegative vertex distance; zero fixes unique decision, hence globally efficient.

Valores singulares: `[5.44566752382907, 5.445667523829065, 1.2777340447530539, 1.2777340447530534, 0.7237781960682401, 0.7237781960682389, 0.6135895267825362, 1.6316168863280864e-16]`. Entropia espectral H=1.0089307463; exp(H)=2.74266683993; d=3.

Grupos (índices zero-based): `[[0, 1, 2, 3], [4, 5, 6, 7]]`; sobreposição máxima=0; menor aresta projetada=2.1796945758.

Justificativa: d<m-1: unchanged minimum-overlap simplicial selector. Coincidências originais não são separadas artificialmente.

Normalização fixa: `{"ideal": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], "nadir": [2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0]}`. Referência aproximada: False.

Custos compartilhados de preparação: `{"ledger": {"limit": 4096, "evaluations": 8, "individual_functions": 64, "gradients": 0, "solver_calls": 0, "cpu_seconds": 0.0, "ceiling": null, "phases": {"efficient_anchor_candidate_verification": 8}}, "cpu_seconds": 13.265625, "wall_seconds": 13.501705699996819, "geometry": {"cpu_seconds": 13.265625, "wall_seconds": 13.500980299999355}, "optimizer_queries": 0, "indicator_queries": 0, "shared_allocation": "once_per_benchmark_separate_not_amortized"}`. A construção independente da referência DTLZ1 tem recibo separado em dtlz1_validation.json.
