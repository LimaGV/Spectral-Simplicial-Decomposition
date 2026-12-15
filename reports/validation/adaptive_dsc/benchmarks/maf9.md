# MAF9 — payoff e decomposição adaptativa

Ótimos individuais e eficiência global: True. A certificação é analítica por família, com conferência de domínio/valor; não se usa não dominância amostral como prova global.

Distância mínima original normalizada: 0.828427124746; âncoras distintas: 8 (tolerância 1e-10).

Certificado maximin: {"upper_bound": 0.8284271247461901, "proof": "on canonical Pareto-edge family, ||delta F_normalized||=2||delta x||/(2*cos(pi/8)); boundary perimeter/8 bounds nearest pair; vertices attain bound", "scope": "canonical certified Pareto-edge family"}.

## Payoff anterior

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1.025712329e-16 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 | 3.626440717e-17 |
| 2 | 0.4058970751 | 7.252881434e-17 | 0.135299025 | 0.7325378163 | 1.44186199 | 1.847759065 | 1.71246004 | 1.115221249 |
| 3 | 0.7325378163 | 0.135299025 | 7.252881434e-17 | 0.4058970751 | 1.115221249 | 1.71246004 | 1.847759065 | 1.44186199 |
| 4 | 1.577161015 | 0.9238795325 | 0.2705980501 | 7.252881434e-17 | 0.2705980501 | 0.9238795325 | 1.577161015 | 1.847759065 |
| 5 | 1.847759065 | 1.71246004 | 1.115221249 | 0.4058970751 | 0 | 0.135299025 | 0.7325378163 | 1.44186199 |
| 6 | 1.44186199 | 1.847759065 | 1.71246004 | 1.115221249 | 0.4058970751 | 3.626440717e-17 | 0.135299025 | 0.7325378163 |
| 7 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 | 0 | 1.467498547e-17 |
| 8 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 | 0 | 1.467498547e-17 |

## Nova payoff

| Âncora | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 | 0 |
| 2 | 0 | 0 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 |
| 3 | 0.5411961001 | 0 | 0 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 |
| 4 | 1.306562965 | 0.5411961001 | 0 | 0 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 |
| 5 | 1.847759065 | 1.306562965 | 0.5411961001 | 0 | 0 | 0.5411961001 | 1.306562965 | 1.847759065 |
| 6 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 | 0 | 0 | 0.5411961001 | 1.306562965 |
| 7 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 | 0 | 0 | 0.5411961001 |
| 8 | 0.5411961001 | 1.306562965 | 1.847759065 | 1.847759065 | 1.306562965 | 0.5411961001 | 0 | 0 |

## Âncoras e certificados

- f1: X=[0.7071067811865476, 0.7071067811865476]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.
- f2: X=[1.0, 0.0]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.
- f3: X=[0.7071067811865476, -0.7071067811865476]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.
- f4: X=[6.123233995736766e-17, -1.0]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.
- f5: X=[-0.7071067811865475, -0.7071067811865476]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.
- f6: X=[-1.0, -1.2246467991473532e-16]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.
- f7: X=[-0.7071067811865477, 0.7071067811865475]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.
- f8: X=[-1.8369701987210297e-16, 1.0]; mínimo=0; edge distance=0; each opposite-line pair has sum>=2*cos(pi/8); equality throughout polygon forbids any strict global dominator.

Valores singulares: `[5.656854249492381, 5.656854249492381, 1.0355993670376577e-15, 5.220467096179006e-16, 5.055154574269055e-16, 2.188837194256229e-16, 1.4410577477061536e-16, 1.0597566677066845e-17]`. Entropia espectral H=0.69314718056; exp(H)=2; d=2.

Grupos (índices zero-based): `[[0, 1, 2], [0, 3, 4], [5, 6, 7]]`; sobreposição máxima=0; menor aresta projetada=2.16478440058.

Justificativa: d<m-1: unchanged minimum-overlap simplicial selector. Coincidências originais não são separadas artificialmente.

Normalização fixa: `{"ideal": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], "nadir": [1.8477590650225735, 1.8477590650225735, 1.8477590650225735, 1.8477590650225735, 1.8477590650225735, 1.8477590650225735, 1.8477590650225735, 1.8477590650225735]}`. Referência aproximada: False.

Custos compartilhados de preparação: `{"ledger": {"limit": 4096, "evaluations": 264, "individual_functions": 2112, "gradients": 0, "solver_calls": 0, "cpu_seconds": 0.03125, "ceiling": null, "phases": {"efficient_anchor_candidate_verification": 264}}, "cpu_seconds": 2.203125, "wall_seconds": 2.287309900002583, "geometry": {"cpu_seconds": 2.125, "wall_seconds": 2.2023551000020234}, "optimizer_queries": 0, "indicator_queries": 0, "shared_allocation": "once_per_benchmark_separate_not_amortized"}`. A construção independente da referência DTLZ1 tem recibo separado em dtlz1_validation.json.
