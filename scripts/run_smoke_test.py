"""Run only the small registered smoke configurations in isolated new directories."""

import json
import os
from datetime import datetime, timezone

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

from dse._legacy.turning import DATA
from dse.environment import ROOT
from dse.runner import run


if __name__ == "__main__":
    destination = ROOT / "results/pilot" / datetime.now(timezone.utc).strftime("smoke_%Y%m%dT%H%M%S%fZ")
    names = ["smoke_test", "smoke_nsgaiii", "smoke_moead", "smoke_nbi"]
    if DATA.exists():
        names.append("smoke_dse")
    summaries = []
    for name in names:
        result = run(ROOT / f"configs/{name}.yaml", destination / name)
        summaries.append({k: result[k] for k in ("problem", "algorithm", "condition",
                                                "evaluations_consumed", "nondominated_count")})
    print(json.dumps({"output": str(destination), "runs": summaries}, indent=2))
