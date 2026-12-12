# Anchor certification and spectral geometry audit

Date: 2026-12-12. No final campaign or evolutionary algorithm comparison.

## Analytical certificates

WFG3: every objective is a nonnegative distance term plus a nonnegative scaled linear shape. Set normalized distance variables to 0.35 so t_M=0. The degenerate coordinates 2..7 become 1/2. For objectives 1..7 choose the first reduced position t1=0; for objective 8 choose t1=1. All eight proven minima are zero. The remaining position blocks can change decisions without changing any payoff row. Rounding residuals are explicitly retained.

MaF9: every line distance is nonnegative, and its edge midpoint is feasible and attains zero. The midpoint is the orthogonal projection of the origin onto the supporting line, so it is the unique minimum-norm decision among infinitely many global minimizers. This rotationally symmetric tie rule was chosen before geometry and does not optimize DSE metrics.

MaF13: put a=sin(pi*x1/2), b=cos(pi*x1/2)*sin(pi*x2/2), c=cos(pi*x1/2)*cos(pi*x2/2). The first three functions are at least a,b,c respectively, with nonnegative residual penalties. With u=a^2, v=b^2, w=c^2, u+v+w=1, every extra objective is at least u+v^5+w^5 >= u+(1-u)^5/16 >= 1/16. The last inequality follows from derivative 1-5*(1-u)^4/16 > 0 on [0,1]. Equality is attained at x1=0, x2=1/2, xj=2*x2*sin(2*pi*x1+j*pi/5), j=3,4,5. Thus f1..f3 minima are zero and f4..f8 minima are 0.0625, with an explicit feasible witness. The extra objectives have the same unique minimizer; they are not five independent optimization problems.

MaF6: zero lower bounds follow from nonnegative factors and x1 endpoints. The chosen g=0 witnesses avoid dominated distance ties. MaF8 minima are uniquely the corresponding target vertices.

## Deterministic policy and numerical corroboration

Policy `analytic-pareto-witness-v1`: WFG3 unused position decisions at normalized 1/2; MaF6 g=0 with unused angular positions at 1/2; MaF8 target vertices; MaF9 minimum norm on each target line. For MaF13 select residual-zero witnesses nearest (x1,x2)=(1/2,1/2), breaking equal shape-distance ties lexicographically. The canonical choices are (0,1/2) for f1, (1/2,0) for f2, (1/2,1) for f3 and (0,1/2) for f4..f8. This restricted shape-witness rule is explicit and is not a claim to minimize full decision norm among all ties.

Executed 120 diagnostics: two full-box vectorized Differential Evolution streams (seeds 12071/12072), each refined by bounded SLSQP, plus four local starts per distinct individual function. DE uses popsize=6, 100 generations, Sobol initialization, one worker, no implicit polishing. Original full bounds and the exact MaF9 feasible mask are retained. Infeasible points have extended objective +infinity in these validation solvers; this can make finite differences fail. Failures are logged and never accepted just because of a solver flag. Total authoritative model queries=632563, individual functions=5060504, measured solver CPU=107.109375s. These are individual-anchor validation costs, not 50,000-query Full/DSE runs. DE nfev counts batches; the recorded vector counter counts every row, including finite differences and final checking. The final canonical construction itself charges exactly eight complete-vector queries (64 individual functions) per instance and zero numerical solver calls.

| Instance | Trials | Solver success | Feasible endpoints | Complete-vector queries |
|---|---:|---:|---:|---:|
| wfg3 | 48 | 13 | 48 | 572439 |
| maf9 | 48 | 31 | 38 | 33776 |
| maf13 | 24 | 16 | 24 | 26348 |

A finite DE run may not converge to zero for high-dimensional WFG3. That is a solver limitation, not a substitute for the nonnegative lower-bound proof plus attaining witness. For MaF13 the five identical extra objectives share the f4 diagnostic trace explicitly; no fictitious additional calls are reported. Solver outcomes vary across initializations: `solver_validation_summary.csv` records each distinct function's best/worst feasible value, lower-bound gap, method/refinement status and costs. A 1e-8 gap column is a numerical diagnostic, not the analytic anchor acceptance tolerance. All observed solver values respect the proven lower bounds. Local finite differences can move away from a nonsmooth attaining witness or terminate at a worse point; these endpoints are not substituted for the certified anchors. Every anchor below is classified **Validada analiticamente**, independently of solver success. All selected anchors were also evaluated through Java with their complete eight-vectors.

## All eight selected decisions and values

### wfg3

| Objective | Proven minimum | Attained | Decision x | Feasible |
|---|---:|---:|---|---|
| 1 | 0 | 3.17206578464e-17 | [0, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
| 2 | 0 | 3.17206578464e-17 | [0, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
| 3 | 0 | 3.17206578464e-17 | [0, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
| 4 | 0 | 3.17206578464e-17 | [0, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
| 5 | 0 | 3.17206578464e-17 | [0, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
| 6 | 0 | 3.17206578464e-17 | [0, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
| 7 | 0 | 3.17206578464e-17 | [0, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
| 8 | 0 | 3.17206578464e-17 | [2, 4, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 10.5, 11.2, 11.9, 12.6, 13.3, 14, 14.7, 15.4, 16.1, 16.8] | True |
### maf9

| Objective | Proven minimum | Attained | Decision x | Feasible |
|---|---:|---:|---|---|
| 1 | 0 | 5.43966107523e-17 | [0.853553390593, 0.353553390593] | True |
| 2 | 0 | 3.62644071682e-17 | [0.853553390593, -0.353553390593] | True |
| 3 | 0 | 3.62644071682e-17 | [0.353553390593, -0.853553390593] | True |
| 4 | 0 | 7.25288143364e-17 | [-0.353553390593, -0.853553390593] | True |
| 5 | 0 | 0 | [-0.853553390593, -0.353553390593] | True |
| 6 | 0 | 0 | [-0.853553390593, 0.353553390593] | True |
| 7 | 0 | 0 | [-0.353553390593, 0.853553390593] | True |
| 8 | 0 | 7.25288143364e-17 | [0.353553390593, 0.853553390593] | True |
### maf13

| Objective | Proven minimum | Attained | Decision x | Feasible |
|---|---:|---:|---|---|
| 1 | 0 | 0 | [0, 0.5, 0.951056516295, 0.587785252292, 1.22464679915e-16] | True |
| 2 | 0 | 0 | [0.5, 0, -0, -0, -0] | True |
| 3 | 0 | 4.32978028118e-17 | [0.5, 1, -1.90211303259, -1.17557050458, -4.89858719659e-16] | True |
| 4 | 0.0625 | 0.0625 | [0, 0.5, 0.951056516295, 0.587785252292, 1.22464679915e-16] | True |
| 5 | 0.0625 | 0.0625 | [0, 0.5, 0.951056516295, 0.587785252292, 1.22464679915e-16] | True |
| 6 | 0.0625 | 0.0625 | [0, 0.5, 0.951056516295, 0.587785252292, 1.22464679915e-16] | True |
| 7 | 0.0625 | 0.0625 | [0, 0.5, 0.951056516295, 0.587785252292, 1.22464679915e-16] | True |
| 8 | 0.0625 | 0.0625 | [0, 0.5, 0.951056516295, 0.587785252292, 1.22464679915e-16] | True |

Full precision, complete eight-objective vectors, lower-bound residuals and acceptance proofs are in `anchors_summary.csv`; decisions/payoffs are in the small versioned `payoff_matrices.npz`. Full solver histories remain in ignored raw files.

## Historical DSE geometry, unchanged

Z-score uses population standard deviations, constant-column tolerance 1e-10, squared singular-value energy, effective-rank rounding to 12 decimals, ceiling dimension bounded by rank and m-1, and the historical Fourier tie convention. The exhaustive minimum-overlap combinatorial selector and all intersection tolerances were left byte-identical. A zero-rank or LP error is never turned into a fake successful decomposition.

| Instance/policy | Effective rank | d | Candidates/degenerate | q | Max overlap | Covered | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| wfg3/canonical | 1 | 1 | 7/21 | 7 | 1.0 | 8 | selected |
| wfg3/equivalent_unused_positions | 1 | 1 | 7/21 | 7 | 1.0 | 8 | selected |
| maf6/canonical | 1 | 1 | 7/21 | 7 | 1.0 | 8 | selected |
| maf6/equivalent_but_dominated_distance_ties | 1.3338383157 | 2 | 21/35 | 4 | 0.0 | 8 | selected |
| maf8/canonical | 2.74266683993 | 3 | 61/9 | 2 | 0.0 | 8 | selected |
| maf9/canonical | 2 | 2 | 56/0 | 3 | 0.0 | 8 | selected |
| maf9/next_vertex | 2 | 2 | 56/0 | 3 | 0.0 | 8 | selected |
| maf9/alternating_endpoints | 2 | 2 | 32/24 | 3 | 0.4999999999999999 | 8 | selected |
| maf9/far_dominated_line_minima | 2.50125672513 | 3 | 16/54 | 2 | 1.0 | 8 | selected |
| maf9/equivalent_tangent_1e-8 | 2 | 2 | 56/0 | — | — | — | numerical_failure |
| maf13/canonical | 1.50699306577 | 2 | 6/50 | 6 | 1.0 | 8 | selected |
| maf13/equivalent_endpoints | 2.10420309159 | 3 | 5/65 | 5 | 1.0 | 8 | selected |
| maf13/equivalent_interior_shape | 1.90135249193 | 2 | 16/40 | 5 | 1.0 | 8 | selected |

The complete CSV includes selected label indices, minimum edge, column extrema/std, singular spectrum/energy/entropy, repeated rows/columns, numerical rank and payoff conditioning. `spectral_details.json` also preserves all normalized payoff matrices, bases and projections for every tested policy. Singular condition numbers are null, not fabricated finite values.

### Nonuniqueness and sensitivity findings

WFG3's unused position ties leave the full payoff and spectral dimension unchanged. MaF6's dominated but individually optimal distance ties change d=1 to d=2 and q=7/100% overlap to q=4/0%; this is why the deterministic Pareto-witness policy matters. MaF8 has unique anchors. MaF9 edge midpoints and consistent vertex endpoints give d=2, q=3, zero overlap, but alternating endpoints raise overlap to 50%; far dominated line minima give d=3, q=2, 100%. Valid on-line perturbations of order 1e-8 preserve d=2 but cause the unchanged HiGHS intersection computation to return model_status Unknown / primal_status Infeasible. That case is recorded as **numerical_failure**, with no q/overlap/coverage certificate; it is not a proof of infeasibility. MaF13's equivalent first-three minimizers can change d from 2 to 3 and q from 6 to 5. Five extra-objective anchors necessarily coincide; the canonical policy also coincides with f1. No alternate anchor family was selected to obtain a better decomposition, and none was passed to a campaign optimizer.

## Remaining campaign blockers

1. Fixed independent reference sets and common normalization for all nine instances, respecting the demonstrated MaF6 off-arc issue and MaF13 full embedding.
2. Numerical robustness of simplex intersections for valid, nearly symmetric anchor perturbations; the mathematical selector was deliberately not changed in this task.
3. Existing NBI degeneracy/feasibility and comparable 50,000-query policy, outside this task's authorized algorithm changes.

The benchmark conventions and deterministic anchor policy are documented on the validation branch for review; no automatic main merge is performed. `results/final` remains empty and campaign flags remain disabled.
