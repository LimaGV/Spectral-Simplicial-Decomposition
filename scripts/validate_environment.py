"""Import dependencies and record environment; no optimization is performed."""

import json

from dse.checkpoint import atomic_json
from dse.environment import ROOT, capture, code_hash

data = capture()
data["code_sha256"] = code_hash()
atomic_json(ROOT / "reports/local/environment.json", data)
print(json.dumps(data, indent=2))
