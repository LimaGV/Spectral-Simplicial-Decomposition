"""Generate the authorized job matrix without executing or enabling any scientific run."""

import argparse
import csv

import yaml

from dse.environment import ROOT
from dse.problems import NAMES


def campaign_rows(protocol, names=None):
    names = protocol["active_instances"] if names is None else names
    rows = []
    for instance in sorted(names):
        for algorithm in protocol["algorithms"]:
            seeds = protocol["new_seeds"] if algorithm != "NBI" else protocol["new_seeds"][:1]
            for condition in protocol["conditions"]:
                for seed in seeds:
                    rows.append({"problem": instance, "algorithm": algorithm,
                                 "condition": condition, "seed": seed, "budget": protocol["budget_total"],
                                 "replicate_type": "deterministic" if algorithm == "NBI" else "stochastic",
                                 "enabled": False})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="reports/validation/references_and_metrics/campaign_plan.csv")
    args = parser.parse_args()
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    configured = yaml.safe_load((ROOT / "configs/benchmarks.yaml").read_text())["instances"]
    if not set(configured) <= set(NAMES) or set(configured) != set(protocol["active_instances"]):
        raise ValueError("Benchmark manifest differs from supported instances")
    rows = campaign_rows(protocol, configured)
    destination = ROOT / args.output
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Prepared {len(rows)} disabled jobs; no evaluations performed")


if __name__ == "__main__":
    main()
