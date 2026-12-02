# Result separation

`pilot/` stores new infrastructure smoke runs only. `final/` remains empty. Historical results are preserved exclusively in `archive/legacy` and must never be presented as new executions. Run outputs and checkpoints are ignored by Git. A completed directory is never overwritten by the runner.
