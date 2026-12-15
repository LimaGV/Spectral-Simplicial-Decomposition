"""Aggregate completed new-run manifests only; no optimizer calls or historical pooling."""

import argparse
import csv
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
rows = [json.loads(p.read_text()) for p in args.directory.rglob("result.json")]
fields = ["problem", "algorithm", "condition", "seed", "mode", "budget_total", "evaluations_consumed",
          "budget_policy", "physical_evaluations_this_run", "run_preparation_queries", "frozen_verification_queries",
          "additional_output_reevaluations", "shared_preparation_reference", "shared_preparation_queries",
          "optimization_unused", "cpu_time", "preparation_time", "wall_time", "igd_plus", "hypervolume", "spacing",
          "gain_entropy", "nondominated_count"]
args.output.parent.mkdir(parents=True, exist_ok=True)
with args.output.open("x", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
print(f"Wrote {len(rows)} completed run records to {args.output}")
