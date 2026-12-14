# Architecture and interfaces

The compact module layout is deliberate: functioning interfaces are preferable to dozens of empty files. `src/dse/_legacy` is a namespaced port of recovered modules, with source and port hashes. Historical campaign and plotting functions are retained for audit; the new runner never calls their old final/pilot campaign entrypoints.

| Component | Responsibility |
|---|---|
| `spectral.py` | orientation/payoff contract and recovered exact SVD conventions |
| `geometry.py` | recovered exhaustive simplices, intersection fractions and cover selection |
| `problems.py`, `maf.py` | eleven permitted instances and canonical/provisional anchors |
| `budget.py` | authoritative complete-vector queries, individual computations, Jacobians, solver calls |
| `optimizers.py` | NSGA-II/III and ParallelMOEAD-Tchebycheff ask/tell, final-batch truncation and original-domain repair |
| `nbi.py` | local/Full CHIM, counted differences, explicit solver acceptance/failure |
| `metrics.py` | full-vector feasible archive, common-reference indicators and turning-only TOPSIS |
| `checkpoint.py` | local trusted optimizer state, content hashes, atomic JSON pointers |
| `runner.py` | validation, campaign gates, allocations, locking, resume, output/provenance |
| `environment.py` | imports, versions, hardware/CPU and source/config hash |

Problem adapters return the original minimization vector F, G<=0 and H=0. SelectedProblem passes a subset to the optimizer while Ledger records every complete vector. Known turning/MaF9 repair lets MOEA/D operate on the same feasible domain despite pymoo's unconstrained MOEA/D interface; an unknown constrained model is rejected. MaF9's invalid regions are represented explicitly and trial points are rejected/resampled rather than clipped into a different domain. NBI uses the original constraints and never uses evolutionary repair to change its proposed solution silently.

Run configuration, instance metadata and the decomposition certificate are separate JSON artifacts. `result.json` records a completed execution; `geometry.json` records the groups, spectrum and anchor diagnostics. NPZ holds payoff/projections, decisions, complete objective vectors, constraints, non-dominated solutions and the full query history. A successful function return does not imply that every NBI solve converged; inspect `solver_status` and actual evaluation consumption.

Checkpoint identity includes config, instance, all installed versions, exact Python version, source/config/lock hash, reference hash and industrial input hash when relevant. Cloudpickle is necessary for pymoo's nested/decorated functions. It is a short-term local recovery mechanism, not a portable long-term scientific storage format. JSON/NPZ are retained for long-term inspection. Checkpoints use immutable payloads and atomic pointer replacement, keeping the newest two payloads. Completed result directories are protected from overwrite. An exclusive PID lock prevents concurrent writers; after abrupt machine termination, inspect the PID and preserve the directory before explicitly recovering a stale lock.

Resume is exact at the last completed checkpoint for the tested evolutionary trajectories. Work performed since the last checkpoint can be lost if the process or host dies; the physical cost of that unpersisted interval is unknown and must not be reported as zero. Preparation itself is not interrupt-resumable: a failed preparation must be retried in a new attempt, preserving its error evidence. NBI checkpoints are at beta boundaries; interrupted nonlinear solves are not falsely resumed from internal solver state.

Sequential execution is default. `run_batch` supports at most two independent processes; each owns its ledger and directory. Thread variables are set to one by the official scripts and CI. GPU use is absent.
