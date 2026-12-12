# Reproducing the scientific audit

The audit uses the frozen Python environment and an external MOEA Framework 5.1
binary distribution. All reference URLs, commits and SHA-256 values are in
`reports/validation/reference_sources.json`. No upstream Java/MATLAB implementation
or runtime binary is redistributed in Git. The Java file here is only an adapter;
MOEA remains a separate LGPL dependency. PlatEMO was inspected, not executed.

From the repository root, in the prepared environment:

```text
python scripts/prepare_validation_references.py
python scripts/validate_maf_and_anchors.py
python -m pytest -q --junitxml=reports/local/maf_validation_tests.xml
python -m ruff check src scripts tests
python scripts/build_validation_reports.py
```

The preparation script verifies every downloaded artifact against the recorded
hash, extracts it only into ignored `.cache/maf-validation`, and compiles the
adapter. Windows uses the recorded portable Temurin JDK 21.0.13.1+2. Linux requires
an existing JDK 21+ on PATH; its exact version must be recorded for a new full
audit. The live publisher HTML snapshot is optional (`--include-paper`) because
publisher markup can change even when the scientific article does not. A hash
mismatch fails explicitly and never rewrites the pinned manifest.

The audit generates a fresh raw run directory, solver traces, numerical/reference
comparisons and geometry diagnostics. Summary files and the small payoff NPZ are
versioned; large input/output arrays and full solver traces stay under ignored
`reports/validation/raw/`. The report generator requires an executed full audit
and the pytest XML; `--skip-solvers` is a limited audit and cannot reproduce the
reported 120 solver trials. The pre-correction MaF9 source is read from the local
backup or the baseline Git commit recorded in `baseline_manifest.json`.

Portable automated tests use fixed vectors obtained by executing the pinned Java
distribution; CI needs neither Java nor the ignored runtime/cache. This checks
Windows/Linux evaluation portability. It does not assert that the full solver
and nearly degenerate geometric audit ran on Linux. The original full audit was
executed on Windows, as its manifest states.

`results/final` stays empty. Campaign gates, historical spectral/combinatorial
code, optimization algorithms and scientific budgets are not changed by these
commands. The status file retains the reference-set, intersection-robustness and
NBI blockers documented in the reports.
