# WFG3 — payoff e decomposição adaptativa

Ótimos individuais e eficiência global: True. A certificação é analítica por família, com conferência de domínio/valor; não se usa não dominância amostral como prova global.

Distância mínima original normalizada: 0; âncoras distintas: 2 (tolerância 1e-10).

Certificado maximin: {"upper_bound": 0.0, "proof": "seven individual zero minima force same efficient objective vector; primary optimum=0", "scope": "all globally efficient individual minima"}.

## Payoff anterior

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 2 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 3 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 4 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 5 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 6 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 7 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 8 | 0.03125 | 0.0625 | 0.1875 | 0.5 | 1.25 | 3 | 7 | 3.172065785e-17 |

## Nova payoff

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 2 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 3 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 4 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 5 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 6 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 7 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 3.172065785e-17 | 16 |
| 8 | 0.03125 | 0.0625 | 0.1875 | 0.5 | 1.25 | 3 | 7 | 3.172065785e-17 |

## Âncoras e certificados

- f1: X=[0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.
- f2: X=[0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.
- f3: X=[0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.
- f4: X=[0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.
- f5: X=[0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.
- f6: X=[0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.
- f7: X=[0.0, 0.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.
- f8: X=[2.0, 4.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 10.5, 11.2, 11.899999999999999, 12.6, 13.299999999999999, 14.0, 14.7, 15.399999999999999, 16.099999999999998, 16.799999999999997]; mínimo=0; zero minimum forces distance=0; f7 or f8 then forces t1 endpoint; full vector unique on that minimum.

Valores singulares: `[7.999999999999997, 5.018344114663217e-16, 1.0420685141903823e-16, 3.139837228377414e-33, 1.3145461737016205e-48, 7.384638851002506e-50, 0.0, 0.0]`. Entropia espectral H=-0; exp(H)=1; d=1.

Grupos (índices zero-based): `[[0, 7], [1, 7], [2, 7], [3, 7], [4, 7], [5, 7], [6, 7]]`; sobreposição máxima=1; menor aresta projetada=8.5523597412.

Justificativa: d<m-1: unchanged minimum-overlap simplicial selector. Coincidências originais não são separadas artificialmente.

Normalização fixa: `{"ideal": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], "nadir": [3.0, 5.0, 7.0, 9.0, 11.0, 13.0, 14.160537727177143, 16.0]}`. Referência aproximada: True.

Custos compartilhados de preparação: `{"ledger": {"limit": 4096, "evaluations": 8, "individual_functions": 64, "gradients": 0, "solver_calls": 0, "cpu_seconds": 0.0, "ceiling": null, "phases": {"efficient_anchor_candidate_verification": 8}}, "cpu_seconds": 0.0, "wall_seconds": 0.002586200000223471, "geometry": {"cpu_seconds": 0.0, "wall_seconds": 0.0013021000013395678}, "optimizer_queries": 0, "indicator_queries": 0, "shared_allocation": "once_per_benchmark_separate_not_amortized"}`. A construção independente da referência DTLZ1 tem recibo separado em dtlz1_validation.json.
