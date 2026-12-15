# MAF13 — payoff e decomposição adaptativa

Ótimos individuais e eficiência global: True. A certificação é analítica por família, com conferência de domínio/valor; não se usa não dominância amostral como prova global.

Distância mínima original normalizada: 0; âncoras distintas: 3 (tolerância 1e-10).

Certificado maximin: {"upper_bound": 0.0, "proof": "five identical extra objectives have unique residual-zero global optimum; primary optimum=0; deterministic shape tie applied", "scope": "all globally efficient individual minima"}.

## Payoff anterior

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 2 | 1 | 4.329780281e-17 | 4.329780281e-17 | 1 | 1 | 1 | 1 | 1 |
| 3 | 1 | 4.329780281e-17 | 4.329780281e-17 | 1 | 1 | 1 | 1 | 1 |
| 4 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 5 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 6 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 7 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 8 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |

## Nova payoff

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 2 | 0.7071067812 | 0 | 0.7071067812 | 0.53125 | 0.53125 | 0.53125 | 0.53125 | 0.53125 |
| 3 | 0.7071067812 | 0.7071067812 | 4.329780281e-17 | 0.53125 | 0.53125 | 0.53125 | 0.53125 | 0.53125 |
| 4 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 5 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 6 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 7 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |
| 8 | 0 | 0.7071067812 | 0.7071067812 | 0.0625 | 0.0625 | 0.0625 | 0.0625 | 0.0625 |

## Âncoras e certificados

- f1: X=[0.0, 0.5, 0.9510565162951536, 0.5877852522924732, 1.2246467991473532e-16]; mínimo=0; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.
- f2: X=[0.5, 0.0, -0.0, -0.0, -0.0]; mínimo=0; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.
- f3: X=[0.5, 1.0, -1.9021130325903073, -1.1755705045849467, -4.898587196589413e-16]; mínimo=0; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.
- f4: X=[0.0, 0.5, 0.9510565162951536, 0.5877852522924732, 1.2246467991473532e-16]; mínimo=0.0625; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.
- f5: X=[0.0, 0.5, 0.9510565162951536, 0.5877852522924732, 1.2246467991473532e-16]; mínimo=0.0625; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.
- f6: X=[0.0, 0.5, 0.9510565162951536, 0.5877852522924732, 1.2246467991473532e-16]; mínimo=0.0625; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.
- f7: X=[0.0, 0.5, 0.9510565162951536, 0.5877852522924732, 1.2246467991473532e-16]; mínimo=0.0625; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.
- f8: X=[0.0, 0.5, 0.9510565162951536, 0.5877852522924732, 1.2246467991473532e-16]; mínimo=0.0625; nonnegative residuals; residual-zero first-three sphere forbids dominance; extra>=u+(1-u)^5/16>=1/16 uniquely at a=0,b=1/2.

Valores singulares: `[7.406560798180414, 3.0237157840738167, 1.1026683546891294e-15, 3.3507577577112794e-16, 6.928394299008787e-18, 6.41666537650907e-33, 6.8190470038351926e-49, 4.7391197163700345e-66]`. Entropia espectral H=0.410116318288; exp(H)=1.50699306577; d=2.

Grupos (índices zero-based): `[[0, 1, 2], [1, 2, 3], [1, 2, 4], [1, 2, 5], [1, 2, 6], [1, 2, 7]]`; sobreposição máxima=1; menor aresta projetada=4.2761798706.

Justificativa: d<m-1: unchanged minimum-overlap simplicial selector. Coincidências originais não são separadas artificialmente.

Normalização fixa: `{"ideal": [0.0, 0.0, 0.0, 0.0625, 0.0625, 0.0625, 0.0625, 0.0625], "nadir": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]}`. Referência aproximada: False.

Custos compartilhados de preparação: `{"ledger": {"limit": 4096, "evaluations": 280, "individual_functions": 2240, "gradients": 0, "solver_calls": 0, "cpu_seconds": 0.0, "ceiling": null, "phases": {"efficient_anchor_candidate_verification": 280}}, "cpu_seconds": 0.03125, "wall_seconds": 0.03334750000067288, "geometry": {"cpu_seconds": 0.015625, "wall_seconds": 0.004138400003284914}, "optimizer_queries": 0, "indicator_queries": 0, "shared_allocation": "once_per_benchmark_separate_not_amortized"}`. A construção independente da referência DTLZ1 tem recibo separado em dtlz1_validation.json.
