"""Explicit, pinned copies for legacy validation after DTLZ1 registration.

The source artifacts never change. Strict ordinary loading still rejects their
old source identity; this entry point records the source and mints a new copy.
No selection, model call or retrospective geometry change is permitted here.
"""

import json

from .environment import ROOT
from .payoff_store import _check_payload, instance_identity, freeze_selection


def migrate_snapshot(store, name, spec, record):
    manifest = json.loads((ROOT / "configs/payoff_archive_566da00.json").read_text())
    _check_payload(record, name, spec)
    pin = manifest["records"].get(name)
    identity = instance_identity(name, spec)
    if (
        pin is None
        or record["record_sha256"] != pin["record_sha256"]
        or record["instance_identity"] != pin["source_identity"]
        or identity != pin["compatible_identity"]
    ):
        raise ValueError("Unpinned archival source or incompatible current kernel")
    result = {
        "status": "SELECTED",
        "problem": name,
        "winner": record["selected"],
        "settings": record["settings"],
        "costs": record["costs"],
        "candidate_bundle": {
            "canonical_x": record["canonical_x"],
            "canonical_payoff": record["canonical_payoff"],
        },
        **record["exploration"],
        "migration_source": {
            "source_commit": manifest["source_commit"],
            "record_sha256": record["record_sha256"],
            "selection_id": record["selection_id"],
            "previous_migration": record.get("migration_source"),
            "reason": "DTLZ1 registry extension; existing objective definitions and geometry unchanged",
        },
        "migration_verification": {
            "model_queries": 0,
            "method": "pinned source and reviewed compatible current kernel; runtime still verifies eight anchors",
            "shared_preparation_costs": "original, unchanged",
        },
    }
    return freeze_selection(store, name, spec, result)
