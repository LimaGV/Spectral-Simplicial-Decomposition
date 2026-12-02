"""Explicit single-run CLI; the final-campaign readiness gate is enforced."""

import os

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

from dse.runner import main

if __name__ == "__main__":
    main()
