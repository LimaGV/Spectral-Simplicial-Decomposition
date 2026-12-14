"""Outer payoff selection; the existing inner spectral/geometric kernel is reused."""

from dataclasses import asdict
from itertools import combinations
from math import gcd, prod
from random import Random
from time import perf_counter, process_time

import numpy as np

from .budget import BudgetExhausted, Ledger
from .checkpoint import fingerprint
from .geometry import select_cover
from .payoff_candidates import CRITERIA_ORDER, POLICY, Settings, generate_candidates
from .spectral import decompose


def combination_schedule(name, bundle, settings):
    """Templates then a seeded full-period traversal of the bounded row product.

    Far supporting-line witnesses are template-only, preserving useful extremes
    without exploding mixed high-rank combinations. No geometry feeds this order.
    """
    seen, schedule = set(), []
    def add(choices, label):
        choices = tuple(choices)
        if choices not in seen and len(schedule) < settings.max_payoffs:
            seen.add(choices)
            schedule.append({"choices": choices, "origin": label})
    for template in bundle["templates"]:
        add(template["choices"], template["label"])
    indices = [[i for i, r in enumerate(pool) if r["accepted"] and r["mixable"]] for pool in bundle["pools"]]
    if any(not row for row in indices):
        return schedule
    total = prod(map(len, indices))
    rng = Random(settings.generation_seed + int(fingerprint({"name": name})[:8], 16))
    offset = rng.randrange(total)
    stride = rng.randrange(1, total + 1)
    while gcd(stride, total) != 1:
        stride = stride % total + 1
    for j in range(total):
        if len(schedule) >= settings.max_payoffs:
            break
        code, choices = (offset + stride * j) % total, []
        for row in indices:
            choices.append(row[code % len(row)])
            code //= len(row)
        add(choices, "seeded_mixed_radix")
    return schedule


def evaluate_geometry(payoff):
    started, cpu = perf_counter(), process_time()
    result = {"status": "INVALID", "maximum_overlap": None, "dimension": None,
              "n_groups": None, "minimum_edge": None}
    try:
        s = decompose(payoff)
        if not s.rank:
            result["reason"] = "zero numerical rank"
            return result
        d = s.dimensions["ceil"]
        points = s.project(d)
        groups, fractions = select_cover(points)
        if (not groups or any(len(g) != d + 1 for g in groups) or
                set().union(*map(set, groups)) != set(range(8))):
            result["reason"] = "no complete eight-objective cover"
            return result
        edge = min(float(np.linalg.norm(points[i] - points[j])) for g in groups for i, j in combinations(g, 2))
        result.update(status="VALID", reason="validated inner geometry and full coverage",
                      maximum_overlap=max(fractions, default=0.), dimension=d,
                      n_groups=len(groups), minimum_edge=edge, groups=[list(g) for g in groups],
                      overlaps=list(fractions), rank=s.rank, singular=s.singular.tolist(),
                      energy=s.energy.tolist(), entropy=s.entropy, effective_rank=s.effective_rank,
                      normalized=s.normalized.tolist(), basis=s.basis.tolist(), projection=points.tolist())
        return result
    except (ArithmeticError, ValueError, np.linalg.LinAlgError) as error:
        result.update(status="INCONCLUSIVE", reason=str(error))
        return result
    finally:
        result.update(cpu_seconds=process_time() - cpu, wall_seconds=perf_counter() - started)


def select_winner(records, settings=Settings()):
    """Set-based lexicographic tiers avoid nontransitive pairwise epsilon sorting."""
    valid = [r for r in records if r["geometry"]["status"] == "VALID"]
    for r in valid:
        g = r["geometry"]
        if (not np.isfinite([g["maximum_overlap"], g["minimum_edge"]]).all() or
                not 0 <= g["maximum_overlap"] <= 1 or not 1 <= g["dimension"] <= 7 or
                not isinstance(g["dimension"], int) or not isinstance(g["n_groups"], int) or
                g["n_groups"] < 1 or g["minimum_edge"] <= 0):
            raise ValueError("Invalid certified geometry criteria")
    if not valid:
        return None
    least = min(r["geometry"]["dimension"] for r in valid)
    valid = [r for r in valid if r["geometry"]["dimension"] == least]
    least = min(r["geometry"]["maximum_overlap"] for r in valid)
    valid = [r for r in valid if r["geometry"]["maximum_overlap"] <= least + settings.overlap_equivalence_atol]
    least = min(r["geometry"]["n_groups"] for r in valid)
    valid = [r for r in valid if r["geometry"]["n_groups"] == least]
    largest = max(round(r["geometry"]["minimum_edge"], settings.edge_round_decimals) for r in valid)
    valid = [r for r in valid if round(r["geometry"]["minimum_edge"], settings.edge_round_decimals) == largest]
    return min(valid, key=lambda r: (r["ordinal"], r["id"]))


def prepare_selection(name, problem, settings=Settings(), ledger=None):
    ledger = ledger if ledger is not None else Ledger(settings.model_query_limit)
    if ledger.evaluations:
        raise ValueError("Payoff preparation requires its own initially empty ledger")
    wall, cpu = perf_counter(), process_time()
    result = {"policy": POLICY, "problem": name, "settings": asdict(settings),
              "status": "BLOCKED", "winner": None, "matrices": []}
    try:
        bundle = generate_candidates(name, problem, settings, ledger)
        result["candidate_bundle"] = bundle
        schedule = combination_schedule(name, bundle, settings)
        cache = {}
        for ordinal, item in enumerate(schedule):
            anchors = [bundle["pools"][i][j] for i, j in enumerate(item["choices"])]
            record = {"ordinal": ordinal, "origin": item["origin"], "choices": list(item["choices"]),
                      "anchor_ids": [r["id"] for r in anchors], "duplicate_of": None}
            record["id"] = fingerprint({"problem": name, "anchor_ids": record["anchor_ids"]})
            if not all(r["accepted"] for r in anchors):
                record["geometry"] = {"status": "INVALID_ANCHOR", "reason": "one or more uncertified individual minimizers"}
                result["matrices"].append(record)
                continue
            payoff = np.asarray([r["F"] for r in anchors])
            key = fingerprint(np.where(payoff == 0., 0., payoff).tolist())
            record["payoff_hash"] = key
            if key not in cache:
                cache[key] = (record["id"], evaluate_geometry(payoff))
                record["geometry_cpu_increment"] = cache[key][1]["cpu_seconds"]
            else:
                record["duplicate_of"] = cache[key][0]
                record["geometry_cpu_increment"] = 0.
            record["geometry"] = cache[key][1]
            result["matrices"].append(record)
        canonical_record = next((r for r in result["matrices"] if r["origin"] == "canonical"), None)
        if canonical_record is not None and np.array_equal(bundle["canonical_payoff"],
                [bundle["pools"][i][j]["F"] for i, j in enumerate(canonical_record["choices"])]):
            result["historical_geometry"] = canonical_record["geometry"]
        else:
            result["historical_geometry"] = evaluate_geometry(bundle["canonical_payoff"])
        winner = select_winner(result["matrices"], settings)
        if winner is not None:
            anchors = [bundle["pools"][i][j] for i, j in enumerate(winner["choices"])]
            result.update(status="SELECTED", winner={**winner, "anchors": anchors,
                          "anchor_x": [r["x"] for r in anchors], "payoff": [r["F"] for r in anchors],
                          "criterion_order": list(CRITERIA_ORDER),
                          "lexicographic_criteria": [winner["geometry"]["dimension"], winner["geometry"]["maximum_overlap"],
                                winner["geometry"]["n_groups"], -winner["geometry"]["minimum_edge"]]})
        else:
            result["reason"] = "no certified complete decomposition among evaluated combinations"
        result["unique_payoffs_evaluated"] = len(cache)
        result["valid_unique_payoffs"] = sum(g["status"] == "VALID" for _, g in cache.values())
        result["combinations_evaluated"] = len(schedule)
    except BudgetExhausted as error:
        result["reason"] = str(error)
    finally:
        result["costs"] = {"ledger": ledger.summary(), "cpu_seconds": process_time() - cpu,
                           "wall_seconds": perf_counter() - wall, "objective_calls_in_payoff_algebra": 0,
                           "objective_calls_in_other_preparation": 0,
                           "shared_allocation": "unresolved; campaign blocked; full cost retained per selected record"}
    return result
