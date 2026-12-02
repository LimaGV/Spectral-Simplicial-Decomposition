# Historical recovery audit

Prepared on 2026-12-02. All numerical optimization records described here are historical, not new scientific executions.

## Discovery and preservation

The original OneDrive `CNBI/simplexo_espectral` location was unavailable. The recovered `Documents/Arquivos recuperados/Documentos/CNBI/simplexo_espectral` tree was found and copied without modifying the source. The snapshot contains **2,877 files, 205,339,651 bytes**, including caches. Every source file has origin, size, purpose and SHA-256 in the local archive manifest. The manifest and full historical data are intentionally not published.

`Resumo_DESC_conversa.md` was located in Codex's visualization history and preserved separately. It contains a prose consolidation and embedded copies of the historical modules; the actual recovered Python files are the authoritative executable snapshot. A supplemental audit compares their hashes where a summary hash is available. No second independent simplexo_espectral source tree was found in the searched Documents, OneDrive, Desktop, Downloads and relevant Codex history/attachments. Related C-NBI Git projects exist and were read only; they are distinct implementations, not silently treated as DSE versions.

The exact `Pre_projeto_Doutorado(1).pdf` filename was not found. A related `Pre_projeto_Doutorado.pdf` was found in the doctoral application documents. It was preserved as a **variant**, with original filename/path/hash in the supplemental local manifest, and text was extracted using pdftotext. Other DOCX versions exist; no claim is made that they are the requested exact revision.

## Recovered implementation

The preserved snapshot has 2,815 unique file contents and 37 groups of identical contents. Duplicate paths are retained with their own provenance; none were deleted. The local inventory records the groups and whether embedded summary hashes agree with the recovered source.

All 19 Python module SHA-256 values embedded in the historical summary match the recovered files. The byte-level preservation audit also confirmed every snapshot hash and every original source hash. Nine related C-NBI reference/test Python files were separately copied with a source manifest and are never imported by the active DSE runner.

Recovered modules include `spectral.py`, `desc.py`, `minimize_overlap.py`, `problems.py`, `turning.py`, `experiment.py`, `desc_experiment.py`, `analysis.py`, `desc_analysis.py`, projection diagnostics, MOEA/D calibration/control scripts, `test_desc.py`, `test_experiment.py`, configuration and the six-version requirements file. Nine central modules are namespaced in `src/dse/_legacy`; the remaining historical scripts are preserved in the archive.

The original optimizer adapters cover NSGA-II, NSGA-III and ParallelMOEAD. PBI appears in the early adapter, while dedicated later scripts calibrate Tchebycheff. No NBI or MOLA implementation was present in this historical DSE tree. A related C-NBI project contains an exact-derivative local NBI solver; it uses different framework/model assumptions and is preserved only as a reference candidate. The new standalone NBI adapter does not claim the validation history of C-NBI.

Figure/statistics modules and all original tests were recovered. Restored tests use namespaced imports and a local-data skip when industrial data are absent. The byte-identical original tests remain in the historical snapshot. No historical campaign entrypoint was executed during preparation.

## Historical result collections

| Collection | `runs.csv` records |
|---|---:|
| pilot | 81 |
| final_run | 1,856 |
| desc_pilot | 333 |
| desc_final | 7,380 |

These counts were read from the preserved CSV files. The archive also contains decision/objective NPZ, payoff matrices, reference sets, figures, statistical tables, geometry certificates, intersection audits, environment records and MOEA/D diagnostic/calibration extensions. Their contents are preserved without relabelling them as new measurements. Existing historical archive/HV validation tables are evidence of prior checks, not a statement that every archived optimization was rerun now.

## Methodological divergences

| Historical artifact | Current closed protocol |
|---|---|
| 42,624 evolutionary evaluations (some cost-adjusted variants) | 50,000 total complete-vector queries, including preparation |
| 20 final seeds 801-820; pilots 4101-4103 | 30 disjoint fresh stochastic seeds |
| 13 instances, including 5-objective cases and other DTLZ families | nine fixed instances, all eight objectives |
| multiple arms, projections and budget factors | only Full/DSE; no ablations |
| initial strict-disjoint selection C | later historical minimum-overlap selection |
| initial MOEA/D PBI | Tchebycheff in both conditions |
| empirical/analytic reference choices and mixed HV estimators labelled per record | fixed common references still to freeze; exact HV currently implemented |
| no NBI/MOLA in DSE | NBI adapter under validation; MOLA conditional and excluded |

The proposal variant discusses spectral dimension/stability and possible algorithms in broader terms; it does not override the recovered implementation's precise squared-singular-value entropy, integer rounding, Fourier tie convention or lexicographic tolerances. Its preliminary figures/tables belong to the earlier archived settings. The explicit task controls the new budget/problem/no-ablation protocol. Mathematical conventions of the recovered core are preserved until scientific review.

## Regression evidence and privacy

Portable tests independently reconstruct canonical DTLZ2 and DTLZ5 and verify their geometry. Local regressions compare freshly built payoffs with original NPZ. Turning reconstructs the original OLS model and verifies dimension two, the three recorded label groups and zero overlap. These checks validate recovered geometry, not new optimization-performance claims.

Original industrial observations, personal proposal, full original paths and historical performance results stay local under ignored directories. Only source code, sanitized documentation/configuration and code hashes are eligible for the initial commit. No repository license is invented. The final local delivery report records exact verification counts and Git/remote status.
