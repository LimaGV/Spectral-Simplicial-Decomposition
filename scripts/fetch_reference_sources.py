"""Archive primary upstream sources and hashes; never execute downloaded MATLAB code."""

import hashlib
import json
import subprocess
import urllib.error
import urllib.request

from dse.checkpoint import atomic_json
from dse.environment import ROOT


def main():
    directory = ROOT / "archive/legacy/upstream"
    directory.mkdir(parents=True, exist_ok=True)
    lookup = subprocess.run(["gh", "api", "repos/BIMK/PlatEMO/commits/master", "--jq", ".sha"],
                            capture_output=True, text=True, check=True)
    commit = lookup.stdout.strip()
    if len(commit) != 40:
        raise ValueError("Invalid upstream commit")
    records = []
    for name in ("MaF6", "MaF8", "MaF9", "MaF13"):
        url = f"https://raw.githubusercontent.com/BIMK/PlatEMO/{commit}/PlatEMO/Problems/Multi-objective%20optimization/MaF/{name}.m"
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read()
        (directory / f"{name}.m").write_bytes(data)
        records.append({"source": url, "commit": commit, "sha256": hashlib.sha256(data).hexdigest(),
                        "purpose": "benchmark_formula_reference_not_executed"})
    mola_url = "https://www.mathworks.com/matlabcentral/mlc-downloads/downloads/submissions/99689/versions/5/download/zip"
    try:
        with urllib.request.urlopen(mola_url, timeout=30) as response:
            data = response.read()
        (directory / "mola_author_candidate.zip").write_bytes(data)
        records.append({"source": mola_url, "sha256": hashlib.sha256(data).hexdigest(),
                        "purpose": "author_MATLAB_candidate_not_executed_or_validated"})
    except (urllib.error.URLError, TimeoutError) as exc:
        records.append({"source": mola_url, "downloaded": False,
                        "reason": type(exc).__name__, "purpose": "MOLA_not_implemented"})
    atomic_json(directory / "manifest.json", records)
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
