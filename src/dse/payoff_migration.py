"""Explicit, pinned migration of the nine a9c1ccb artifacts; never select again."""

import json
from time import perf_counter, process_time

from ._legacy.turning import DATA
from .budget import Ledger
from .checkpoint import fingerprint
from .environment import ROOT
from .payoff_store import _check_payload, freeze_selection, instance_identity, restore_for_run
from .problems import BASE_NAMES

SOURCE_COMMIT = "a9c1ccbecda1f480ac2d896ee2162bc8e2689ba3"
SOURCE_STORE = "data/payoffs/geometric-payoff-selection-v2"
PRESERVED_FIELDS = ("selected", "settings", "costs", "canonical_x", "canonical_payoff", "exploration")


def validate_source_record(record, name, spec):
    """Check original integrity AND a pinned source identity, not the new kernel.

    This is a separate migration entry point. Normal loading still requires the
    current identity and rejects these old records. The pin also works in shallow
    CI clones; no historical code is executed and no integrity check is disabled.
    """
    if name not in BASE_NAMES:
        raise ValueError("Only pre-extension instances can migrate")
    _check_payload(record, name, spec)
    manifest = json.loads((ROOT / "configs/payoff_migration_a9c1ccb.json").read_text())
    if manifest["source_commit"] != SOURCE_COMMIT or set(manifest["records"]) != set(BASE_NAMES):
        raise ValueError("Invalid pinned migration source")
    pin = manifest["records"][name]
    if record["record_sha256"] != pin["record_sha256"] or record["selection_id"] != pin["selection_id"]:
        raise ValueError("Source artifact is not the pinned original")
    expected = {"kernel_sha256": fingerprint(manifest["kernel_files"]),
                "spec_sha256": pin["spec_sha256"], "packages": manifest["packages"],
                "data_sha256": instance_identity(name, spec)["data_sha256"] if name == "turning" else None}
    if fingerprint(spec) != pin["spec_sha256"] or record["instance_identity"] != expected:
        raise ValueError("Original source, packages, instance or private data differ")
    if name == "turning" and not DATA.exists():
        raise FileNotFoundError("Private industrial input is required for migration")
    return record


def migrate_record(record, name, spec, problem, destination):
    validate_source_record(record, name, spec)
    wall, cpu = perf_counter(), process_time()
    ledger = Ledger(8)
    restore_for_run(record, problem, ledger)
    provenance = {"source_commit": SOURCE_COMMIT, "source_policy": record["policy"],
                  "source_registry": SOURCE_STORE, "record_sha256": record["record_sha256"],
                  "selection_id": record["selection_id"], "instance_identity": record["instance_identity"],
                  "preserved_payload_sha256": fingerprint({k: record[k] for k in PRESERVED_FIELDS}),
                  "method": "certified eight-query verification; no candidate generation or selection"}
    verification = {"ledger": ledger.summary(), "cpu_seconds": process_time() - cpu,
                    "wall_seconds": perf_counter() - wall,
                    "allocation": "separate migration overhead; original shared preparation costs retained unchanged"}
    result = {"status": "SELECTED", "problem": name, "winner": record["selected"],
              "settings": record["settings"], "costs": record["costs"],
              "candidate_bundle": {"canonical_x": record["canonical_x"], "canonical_payoff": record["canonical_payoff"]},
              "migration_source": provenance, "migration_verification": verification, **record["exploration"]}
    migrated = freeze_selection(destination, name, spec, result)
    if any(migrated[key] != record[key] for key in PRESERVED_FIELDS):
        raise ArithmeticError("Migration changed a frozen scientific payload")
    return migrated
