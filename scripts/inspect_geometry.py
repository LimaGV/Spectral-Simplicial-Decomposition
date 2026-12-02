"""Inspect a fresh authorized payoff without launching an optimizer campaign."""

import argparse
import json

import yaml

from dse.budget import Ledger
from dse.environment import ROOT
from dse.geometry import select_cover
from dse.problems import anchor_decisions, make_problem
from dse.spectral import decompose

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--problem", choices=["dtlz2", "dtlz5", "turning"], default="dtlz2")
args = parser.parse_args()
spec = yaml.safe_load((ROOT / f"configs/problems/{args.problem}.yaml").read_text())
p = make_problem(spec)
ledger = Ledger(100)
x, payoff, diagnostics = anchor_decisions(args.problem, p, ledger)
spectrum = decompose(payoff)
groups, overlaps = select_cover(spectrum.project(spectrum.dimensions["ceil"]))
print(json.dumps({"problem": args.problem, "effective_rank": spectrum.effective_rank,
                  "dimension": spectrum.dimensions["ceil"], "groups": groups,
                  "max_overlap": max(overlaps, default=0.), "evaluations": ledger.summary()}, indent=2))
