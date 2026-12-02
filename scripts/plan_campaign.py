"""Generate the authorized job matrix without executing or enabling any scientific run."""

import csv

import yaml

from dse.environment import ROOT


def main():
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    rows = []
    for instance in sorted((ROOT / "configs/problems").glob("*.yaml")):
        for algorithm in protocol["algorithms"]:
            seeds = protocol["new_seeds"] if algorithm != "NBI" else protocol["new_seeds"][:1]
            for condition in protocol["conditions"]:
                for seed in seeds:
                    rows.append({"problem": instance.stem, "algorithm": algorithm,
                                 "condition": condition, "seed": seed, "budget": 50000,
                                 "replicate_type": "deterministic" if algorithm == "NBI" else "stochastic",
                                 "enabled": False})
    destination = ROOT / "reports/local/campaign_plan.csv"
    with destination.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    template = dict(schema=1, mode="campaign", problem="dtlz2", algorithm="NSGA-II",
                    condition="Full", seed=protocol["new_seeds"][0], budget=50000, population=48)
    path = ROOT / "configs/campaign_template.yaml"
    if path.exists():
        raise FileExistsError("Campaign template already exists")
    path.write_text(yaml.safe_dump(template, sort_keys=False), encoding="utf-8", newline="\n")
    print(f"Prepared {len(rows)} disabled jobs; no evaluations performed")


if __name__ == "__main__":
    main()
