"""Controlled independent infrastructure jobs: a YAML list of config/output pairs."""

import argparse
import os
from pathlib import Path

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import yaml  # noqa: E402

from dse.runner import run_batch  # noqa: E402


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=[1, 2], default=1)
    args = parser.parse_args()
    jobs = yaml.safe_load(args.plan.read_text(encoding="utf-8"))
    results = run_batch([(Path(job["config"]), Path(job["output"])) for job in jobs], args.workers)
    print(f"Completed {len(results)} independent infrastructure runs")
