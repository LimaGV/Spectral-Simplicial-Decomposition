**Escopo ativo revisado em 15/12/2026, depois dos pilotos:** oito benchmarks, três algoritmos, Full × DSC, 1.440 execuções desativadas. A seleção da payoff usa distância mínima original normalizada; dimensão espectral é uma propriedade medida. Ver [método adaptativo](adaptive_dsc.md) e [relatório](../reports/validation/adaptive_dsc/summary.md). As descrições anteriores abaixo permanecem como histórico quando divergirem do protocolo revisado.

# Implemented methodology

The principal rule is the historical **minimum-overlap** variant in `minimize_overlap.py`, not the earlier strict-disjoint arm C. The source snapshot and namespaced port are distinguishable by SHA-256 in `legacy_port_manifest.json`. DSE is the current project name; DESC denotes historical artifacts.

## Payoff and orientation

All internal objectives are minimized. A physical maximization response receives sign -1. For each objective i select an individual minimizer x_i and construct P_ij = f_j(x_i). Historical anchor conventions remain in the archived implementation. The current WFG3/MaF6/MaF8/MaF9/MaF13 adapter uses certified analytic witnesses with deterministic policy `analytic-pareto-witness-v1`, documented and tested in the [anchor audit](../reports/validation/anchors_validation_report.md). Other recovered instances keep their existing conventions. Anchor nonuniqueness affects the spectrum and is part of the instance definition; equivalent minima do not imply equivalent decompositions.

For column j, z_ij = (P_ij - mean(P_:j)) / std(P_:j), with population standard deviation (`ddof=0`). A column is constant when its standard deviation is at most 1e-10 times max(1, max_i |P_ij|); it is replaced by zero. Columns are centered once more after division.

## Spectral dimension

The optional outer policy `geometric-payoff-selection-v2` compares bounded, certified payoff candidates using spectral dimension, maximum overlap, group count and negative minimum global edge, in that order. It calls the unchanged spectral and inner combinatorial methods for each candidate. The winner is frozen once per instance and reused independently of optimization algorithm or run seed. The historical anchor policy remains available for regression. See [candidate generation and validation](../reports/validation/payoff_selection_v2/payoff_selection_method.md) and the separate shared-preparation cost accounting.

Z = U Sigma V^T. The numerical rank counts sigma_k > 1e-10 sigma_1. Let p_k = sigma_k^2 / sum_l sigma_l^2 over numerical nonzero singular values. Then

\[
H=-\sum_k p_k\ln p_k,\quad r_{eff}=\exp(H),\quad
d=\min\{rank(Z),m-1,\max(1,\lceil round(r_{eff},12)\rceil)\}.
\]

The zero-rank case has effective rank zero and no admissible projection: the runner fails explicitly. The projected anchors are Q = Z V_d. Repeated singular subspaces are resolved against a fixed real Fourier basis, exactly as in the historical code. A truncated tied subspace can depend on that convention and label order. Spectral dimension describes the chosen payoff, not a proof of Pareto-front intrinsic dimension.

## Geometry and exact selection

Enumerate all subsets of exactly d+1 labels. A simplex is admissible if the smallest singular value of its edge matrix is greater than 1e-10 max(1, largest singular value). With eight labels all candidates are enumerated; the heuristic/scalable historical selector is not used by the new runner.

For two admissible simplex hulls A and B,

\[
O(A,B)=\frac{vol_d(A\cap B)}{\min(vol_d(A),vol_d(B))}.
\]

Length is used in one dimension. The current public geometry adapter uses exact rational active-set enumeration on the encoded binary64 coordinates in 1D/2D. In higher dimensions, barycentric maps define halfspaces; joined coordinates are translated/scaled, halfspace normals are normalized, and a HiGHS LP finds a strict interior witness for HalfspaceIntersection/ConvexHull. Ambiguous 3D cases use exact rational enumeration; unresolved cases in higher dimensions raise an explicit numerical status. The archived implementation remains unchanged. The [geometry audit](../reports/validation/geometry_robustness/geometry_robustness_summary.md) records the numerical changes and independent checks.

Empty intersections and contacts of dimension below d have zero ambient volume, but retain distinct existence/dimension statuses. Overlap ratios no larger than 1e-8 are treated as zero by selection; ratios within 1e-8 of one become one. LP slack is not a volume threshold: a small contained simplex still has normalized overlap one. LP failures are never converted into disjointness. The structured API distinguishes INTERSECTION_CONFIRMED, DISJOINT_CONFIRMED, NUMERICALLY_INCONCLUSIVE, DEGENERATE_SIMPLEX and INVALID_INPUT.

Among families whose union covers every original objective label, minimize lexicographically:

1. Maximum pairwise overlap O (zero for a singleton family).
2. Number of simplex groups.
3. Negative minimum edge length across all groups.
4. Negative sum of each group's minimum edge length.
5. Sorted candidate indices.

Edge comparisons use the historical rounding to 12 decimals. Feasibility is monotone in the overlap cap; binary search over all observed caps and exact branch-and-bound cover enumeration identify the minimum cap. At that cap, enumerate minimum-cardinality covers and apply edge/index tie-breaking. Coverage by labels is mandatory even when anchor positions coincide.

The older disjointness certificate uses a barycentric-weight LP margin with 1e-8 tolerance; it is retained for regression and historical interpretation. That margin is not a volume fraction.

## Optimization and global archive

Each group selects original objective columns, preserving decision bounds and original constraints. The adapters evaluate all eight objectives at every trial point, then pass the selected columns to the optimizer. Each such call consumes one complete-vector query and eight individual function computations. The union uses those already computed complete vectors; an additional re-evaluation is unnecessary and is explicitly recorded as zero. No cached decomposition is presented as newly prepared.

The global archive removes duplicate decisions, rejects infeasible points (inequality/equality tolerance 1e-8), and filters strict dominance in all eight minimization objectives. It never filters only within a subgroup. Solutions optimized in projected space are not constrained to a spectral line or simplex.

```text
create hard ledger for this execution
if DSE or NBI: obtain original individual anchors; charge model queries
if DSE: Z-score -> SVD -> effective dimension -> exhaustive minimum-overlap cover
split the full optimization-only budget among frozen objective groups by quotient/remainder
optimize each group in the original domain; checkpoint actual state
collect completed group decisions and the full vectors already charged
filter feasibility, duplicate decisions, global Pareto dominance
compute diagnostics against a fixed independent reference, if available
write immutable completed result plus provenance and numerical statuses
```

## NBI implementation and limitations

The adapter follows the Das-Dennis quasi-normal form. For a group of k objectives, use its corresponding k anchor decisions and payoff submatrix. Subtract the diagonal ideal and apply fixed positive payoff ranges. With normalized payoff columns Phi and beta >= 0, sum(beta)=1, solve max t subject to

\[
\bar F(x)=\Phi\beta+t\hat n,\qquad
\hat n=-\Phi\mathbf1/\|\Phi\mathbf1\|,
\]

plus the original domain and constraints. Unit scaling of the quasi-normal changes t's units, not the line. This is explicitly a quasi-normal choice; it is not the unique orthogonal normal used by a separate recovered C-NBI implementation.

SLSQP handles systems with no more equalities than decision variables plus t. Overdetermined systems use trust-constr with dense SVD factorization. Neither method guarantees feasibility or global convergence. Finite differences are implemented through the same ledger, including the base point and every perturbed objective-vector evaluation; scalar and constraint Jacobian calls are counted separately from solver invocations. Acceptance requires solver success, box/domain feasibility and NBI residual <=1e-7, checked with a full-vector cache lookup or a new optimization query when necessary. Degenerate CHIM, nonconvergence and budget exhaustion are recorded; no fallback optimizer is substituted. Accepted points may still be dominated and are subject to global filtering.

DTLZ5 Full has an affine-rank-deficient canonical CHIM and therefore produces a declared degeneracy, not fabricated points. Some local CHIMs can also be degenerate. Turning Full has eight NBI equations but only four variables including t, requiring explicit feasibility investigation. The initial finite beta lattice does not guarantee use of all 50,000 queries; the campaign remains blocked pending a comparable, reviewed NBI allocation policy. No budget padding is used.

Reference: [Das and Dennis, SIAM J. Optimization 8(3), 631-657 (1998)](https://doi.org/10.1137/S1052623496307510); [author technical report](https://repository.rice.edu/bitstream/1911/101880/1/TR96-19.pdf).

Optimization budget policy: Full and DSE each receive 50,000 complete eight-objective queries for search, including initialization and new finite-difference/constraint queries. Frozen groups receive quotient/remainder allocations computed dynamically. Preparation/verification/final reevaluation are separate. NBI caches full vectors; a cache hit has no new physical charge. Final reevaluation happens only after search is sealed and cannot guide new iterations. [Accounting evidence](../reports/validation/optimization_budget/summary.md).
