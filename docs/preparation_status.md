**Escopo ativo revisado em 15/12/2026, depois dos pilotos:** oito benchmarks, três algoritmos, Full × DSC, 1.440 execuções desativadas. A seleção da payoff usa distância mínima original normalizada; dimensão espectral é uma propriedade medida. Ver [método adaptativo](adaptive_dsc.md) e [relatório](../reports/validation/adaptive_dsc/summary.md). As descrições anteriores abaixo permanecem como histórico quando divergirem do protocolo revisado.

# Infrastructure preparation status

Prepared on 2026-12-02. This report concerns the environment and software; it does not report new scientific optimization results.

The local workspace has Python 3.12.15 and a functional `.venv`. uv 0.12.23 resolved 35 packages including the editable project. The six original scientific package versions were retained: NumPy 2.4.4, SciPy 1.17.1, pymoo 0.6.2, moocore 0.3.2, Matplotlib 3.10.8 and PyYAML 6.0.3. Cloudpickle 3.1.2 supports checkpoints; pytest 9.0.2, pytest-cov 7.0.0 and Ruff 0.15.6 are development dependencies. Frozen lock/sync and import checks passed. Hardware is an Intel Core i5-12400F, 12 logical CPUs, approximately 16 GB installed RAM, with no GPU use.

Local automated verification passed **46 tests**, including all **13 restored historical tests**. Ruff and compile/import checks passed. Tests cover numerical orientation, payoff, constant columns, Z-score/SVD, effective dimension, simplex validity/intersection, complete coverage, lexicographic selection against independent enumeration, full-vector dominance, metrics, exact nonmultiple budgets, checkpoint corruption/identity, exact interruption/resume and two-process independent execution. Three evolutionary adapters also passed small DSE tests in the original turning domain.

| Algorithm | Classification | Evidence boundary |
|---|---|---|
| NSGA-II | Validated for infrastructure | Full/DSE smoke budgets, original domain and deterministic checkpoint recovery |
| NSGA-III | Validated for infrastructure | Full/DSE smoke budgets, original domain and deterministic checkpoint recovery |
| MOEA/D-Tchebycheff | Validated for infrastructure | Same decomposition in both arms; Full/DSE budgets/domain/recovery |
| NBI | Implemented, awaiting campaign numerical tests | Accepted local DTLZ5 solves with independently counted calls; Full DTLZ2 smoke; explicit degeneracy/budget status; not campaign-certified |
| MOLA | Not implemented | Author MATLAB candidate/publication identified; ZIP rejected by host; excluded |

The smoke suite runs NSGA-II Full with 96 queries, NSGA-III/MOEA/D Full with 95 each, NBI Full below its 500-query ceiling (solver statuses retained), and turning NSGA-II DSE with 104 total queries including its eight payoff queries. It saves/reloads structured artifacts and computes available indicators using explicitly smoke-only references. Other executed small tests remain infrastructure diagnostics. No result from these checks is a final scientific measurement.

Historical preservation includes 2,877 files (205,339,651 bytes), 2,815 unique contents and 37 duplicate-content groups. All copied and original file hashes passed; 19 embedded summary module hashes agree. The exact requested PDF revision was absent; a related proposal variant was preserved separately. Canonical DTLZ2/DTLZ5 payoff regressions match original NPZ; turning reproduces dimension two, three triangles, complete coverage and zero selected overlap. Original source/results were not modified.

The private GitHub repository is [LimaGV/Spectral-Simplicial-Decomposition](https://github.com/LimaGV/Spectral-Simplicial-Decomposition), with `main` as the principal branch. The actual initial commit, push and hosted CI state are recorded in the final local delivery report and Git history. No LICENSE was selected. Archive/data/results/environment reports are excluded from the commit. CI exercises the portable suite on Windows and Ubuntu; data-dependent tests skip explicitly in a clean checkout.

Nine authorized instance definitions, the four required algorithms and both conditions are configured. The 30 fresh stochastic seeds are disjoint from the historical CSV/configuration seed inventory. A 1,638-job plan was generated with every job disabled. The hard evaluation ledger counts full queries, individual functions, Jacobian/gradient invocations, solver calls and model CPU; checkpoint/run identities include code, config, data/reference hashes, exact Python and all package versions.

The final campaign remains disabled. Actual numerical blockers are independent MaF cross-validation (especially MaF9 domain repair), robust/certified anchors for WFG3/MaF9/MaF13, final independent references/common normalization, and NBI feasibility/degeneracy plus a comparable 50,000-query policy. Industrial-data distribution and license selection are publication/reproduction issues, not a reason to block local computational validation. Conditional MOLA is not a prerequisite for the initial mandatory campaign.
