# MaF mathematical and numerical validation

Date: 2026-12-12. Eight objectives throughout.

This is an infrastructure/scientific-definition audit, separate from the disabled optimization campaign. No IGD+/HV comparison or campaign optimization was performed.

## Sources, exact versions and independence

Primary equations: [Cheng et al. (2017), DOI 10.1007/s40747-017-0039-7](https://doi.org/10.1007/s40747-017-0039-7). PlatEMO commit `d0427d9f294ab40aef3860ff89ac1a255405636f` and MOEA Framework 5.1 commit `59158b88e774dc854937db4360959fb14a6b85b6` are pinned with SHA-256 in `reference_sources.json`. The Java binary distribution was executed using a SHA-256-verified portable Temurin JDK 21.0.13.1+2.

The original Python implementation was a PlatEMO port. MOEA explicitly says it referenced PlatEMO and adopted its conventions; agreement of those two is not independent evidence about an ambiguous formula. Therefore a separate scalar equation oracle was written from the article, using scalar products/sums and an independently constructed winding-angle domain oracle for all unordered intersecting line pairs. No production MaF functions are imported by that oracle. MOEA's Apache-geometry implementation adds a cross-language check; it is not counted as a second independent mathematical definition.

## Executed comparison

| Problem | State | Points | Max absolute error across both references | Note |
|---|---|---:|---:|---|
| maf6 | VALIDADO COM RESSALVAS | 1138 | 4.263256415e-14 | Canonical pi retained; paper prints 1. The g=0 arc is not a complete M=8 reference. |
| maf8 | VALIDADO | 3163 | 1.818989404e-12 | Vertex distances, vertex order, box and unique individual minima agree. |
| maf9 | VALIDADO COM RESSALVAS | 3787 | 9.094947018e-12 | Corrected open boundaries per paper; explicit domain constraint, tolerance 1e-10; MOEA uses 1e-5. |
| maf13 | VALIDADO COM RESSALVAS | 1335 | 0.0625 | n=D=5 retained; objectives 4..8 are identical; full 8D front is not a unit sphere. |

9,423 deterministic input points were evaluated per implementation, each returning eight objectives. All 64 per-objective/reference comparisons passed the stated tolerances. Inputs include whole-box and local scrambled Sobol designs (fixed seeds), center, box faces/vertices, next-boundary points, Pareto/linkage witnesses, supporting-line points and the complete reflected-region edge set. Repeated scalar/batch production calls and repeated independent JVM calls were deterministic; the latter were bitwise identical.

### Numerical acceptance and scale

For MaF6/MaF13: abs(error) <= 5e-12 + 5e-13*abs(reference). The relative margin covers binary64 trigonometric/product/power accumulation. For planar distance functions, add 64*eps*max(1,||x||_2): cancellation near a supporting line is governed by the coordinate scale, not by a near-zero distance. At |x| about 10,000 a fixed absolute tolerance alone would incorrectly reject cancellation-level errors. The report preserves raw absolute and relative errors; relative error can be one near a zero distance and is not by itself an acceptance test. Independent 80-digit Decimal radical formulas for the octagon verify the large-coordinate cases (`maf9_high_precision_checks.csv`). The MaF13 maximum absolute difference 0.0625 occurs at a very large objective scale; its maximum recorded non-near-zero relative error is below 6e-15, not a change to the formula.

### Explicit discrepancies and corrections

MaF6 equation 12 prints 1 rather than pi in the second angular branch. The existing pi convention matches both pinned implementations and is retained explicitly. The literal printed version differs by up to 124.661790965 in the executed design; this is a substantive formula discrepancy, not roundoff. MaF13's undefined n in its residual is interpreted as the decision dimension D=5; the first three modulo-index sets and repeated extra functions agree with both sources. The MOEA package comment calls this equation 19; in the current article rendering the residual is equation 39. The expression, rather than numbering, identifies the convention.

MaF9 originally rejected closed forbidden-region boundaries. The paper explicitly leaves those boundaries feasible, and MOEA checks strict INSIDE. The corrected production mask agrees with the independent article-derived oracle on all 3787 points: before=120 mismatches, after=0. All 80 differences versus MOEA are within its 2e-5 boundary band; outside that band there are zero disagreements. All 16 nonconvex regions are retained. No convex hull, clipping-to-main-polygon simplification, or restriction to segments replaces the original definition. The Python evaluation deterministically returns raw F and G=+1/-1; the original evolutionary domain repair resamples invalid decisions. MOEA evaluates invalid input by changing its decisions randomly, so the audit adapter deliberately inspects raw line distances and isInvalid before repair. Comparison of valid evaluations invokes the unmodified MOEA evaluate method.

The first Ubuntu CI run also exposed a ray-casting parity defect: skipping edges with vertical rise <=1e-15 could omit one real crossing. This could classify a distant exterior point as inside, with platform-dependent results for nearly horizontal reflected edges. A deterministic regression reproduces it with a quadrilateral bottom rise of binary64 epsilon: the old routine marks (-3,epsilon/2) invalid, though it is outside the x in [2,4] polygon. The corrected routine discards only exactly horizontal edges. The original regions, strict-boundary convention and 1e-10 geometric tolerance are retained. The full comparison, solvers and test suite were repeated after this correction.

Constructor checks now reject M<3, MaF6 without a distance variable, noncanonical MaF13 D!=5, and nonfinite/malformed decisions. The nine configured instances and optimizer algorithms are unchanged.

## Geometric properties and limits of front claims

MaF8's Pareto decision set is the regular polygon: projection onto its convex hull improves all vertex distances for an exterior point; an interior convex combination of vertices rules out domination by a distinct point via the squared-distance identity. Targets have unit radius, correct order and unique zero-distance individual minima.

Inside MaF9's polygon, all distances are affine and the 8D objective-space distance is exactly twice the 2D decision-space distance. Supporting lines, including four parallel pairs, are used; distance to a segment would be a different problem. Zero-distance minimizers extend along complete supporting lines, including feasible exterior points; this makes anchor ties scientifically consequential.

The MaF6 g=0 image is a one-dimensional spherical arc, and changing unused angular decisions at g=0 leaves it unchanged. However, it is not certified as the complete front. A valid witness x1=0, x2..x17=1 has g=2.5, f8=0 and f1=0.0304718601, whereas the only g=0 arc point with f8<=0 has f1=0.125. Thus the entire g=0 arc cannot dominate this witness. Compactness and continuity imply that restricting a complete Pareto reference to that arc is unjustified. This is an inference/proof from the adopted equations, not a new optimizer comparison; the formula is left unchanged.

For MaF13, residual-zero decisions put only the first three objectives on a unit sphere. At x=(0,0,0,0,0), the full eight-vector has norm sqrt(6), not one. The repeated extra coordinates must be included in any final reference/normalization.

## Tests and portability

Local pytest result: {'tests': 72, 'failures': 0, 'errors': 0, 'skipped': 0}. Ruff is checked separately. New tests cover executed external Java fixtures, the scalar oracle, exact domains, strict forbidden regions, malformed inputs, 80-digit checks, analytic witnesses and anchor sensitivity. Portable fixtures and tests also run in Windows/Ubuntu CI. The full Java/solver/near-degenerate geometry audit is a Windows measurement unless a separate full-run manifest is supplied.
