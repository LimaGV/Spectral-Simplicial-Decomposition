import copy
import json
from unittest.mock import patch

import pytest
import yaml

from dse.checkpoint import fingerprint
from dse.environment import ROOT
from dse.payoff_migration import PRESERVED_FIELDS, migrate_record, validate_source_record
from dse.payoff_store import _check_record
from dse.problems import make_problem

PUBLIC_BASE = ("dtlz2", "dtlz5", "dtlz6", "wfg3", "maf6", "maf8", "maf9", "maf13")


def original(name):
    record = json.loads((ROOT / f"reports/validation/payoff_selection_v2/frozen_benchmarks/{name}.json").read_text())
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    return record, spec


@pytest.mark.parametrize("name", PUBLIC_BASE)
def test_migration_preserves_exact_payload_and_revalidates_without_selection(tmp_path, name):
    record, spec = original(name)
    with pytest.raises(ValueError, match="source"):
        _check_record(record, name, spec)
    assert validate_source_record(record, name, spec) is record
    with patch("dse.payoff_candidates.generate_candidates", side_effect=AssertionError("no search")), \
            patch("dse.payoff_selection.select_winner", side_effect=AssertionError("no new selection")):
        migrated = migrate_record(record, name, spec, make_problem(spec), tmp_path)
    assert all(migrated[field] == record[field] for field in PRESERVED_FIELDS)
    assert migrated["record_sha256"] != record["record_sha256"]
    assert migrated["migration_source"]["record_sha256"] == record["record_sha256"]
    assert migrated["migration_source"]["selection_id"] == record["selection_id"]
    assert migrated["migration_verification"]["ledger"]["evaluations"] == 8
    _check_record(migrated, name, spec)


def test_migration_rejects_corruption_forged_original_and_changed_spec():
    record, spec = original("dtlz5")
    forged = copy.deepcopy(record)
    forged["costs"]["cpu_seconds"] += 1.
    with pytest.raises(ValueError, match="Corrupt"):
        validate_source_record(forged, "dtlz5", spec)
    forged["record_sha256"] = fingerprint({k: v for k, v in forged.items() if k != "record_sha256"})
    with pytest.raises(ValueError, match="pinned original"):
        validate_source_record(forged, "dtlz5", spec)
    with pytest.raises(ValueError, match="differ"):
        validate_source_record(record, "dtlz5", {**spec, "reference_status": "changed"})
