"""Verify preserved originals and record duplicates/reference provenance without disclosure."""

import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from dse.checkpoint import atomic_json
from dse.environment import ROOT


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    archive = ROOT / "archive/legacy"
    recovered = archive / "recovered/simplexo_espectral"
    with (archive / "manifest.csv").open(encoding="utf-8-sig", newline="") as stream:
        records = list(csv.DictReader(stream))
    failures, originals_changed = [], []
    duplicates = defaultdict(list)
    for record in records:
        path = recovered / record["relative_path"]
        if digest(path) != record["sha256"]:
            failures.append(record["relative_path"])
        if digest(record["source"]) != record["sha256"]:
            originals_changed.append(record["source"])
        duplicates[record["sha256"]].append(record["relative_path"])
    summary = (archive / "Resumo_DESC_conversa.md").read_text(encoding="utf-8")
    embedded_hashes = []
    # Exact filenames followed by the consolidation's SHA-256 before the next section.
    for filename, expected in re.findall(r"### ([\w/]+\.py)\s.*?SHA-256 `([a-f0-9]{64})`", summary, re.S):
        path = recovered / filename
        if path.exists():
            embedded_hashes.append({"file": filename, "summary_sha256": expected,
                                    "actual_sha256": digest(path), "matches": digest(path) == expected})
    counts = {}
    for collection in (recovered / "results").iterdir():
        path = collection / "runs.csv"
        if path.exists():
            with path.open(encoding="utf-8-sig", newline="") as stream:
                counts[collection.name] = sum(1 for _ in csv.DictReader(stream))
    report = {"file_count": len(records), "bytes": sum(int(r["bytes"]) for r in records),
              "snapshot_hash_failures": failures, "original_hash_changes": originals_changed,
              "unique_contents": len(duplicates),
              "duplicate_groups": {h: paths for h, paths in duplicates.items() if len(paths) > 1},
              "summary_source_checks": embedded_hashes, "historical_run_records": counts,
              "original_project_modified": bool(originals_changed),
              "scientific_final_runs_started": False}
    atomic_json(ROOT / "reports/local/historical_inventory.json", report)
    supplementary = []
    known = [
        (archive / "Resumo_DESC_conversa.md", str(Path.home() / ".codex/visualizations/2026/11/14/01a1dc61-8d0a-79f3-be0a-a7486468d543/Resumo_DESC_conversa.md"), "historical_consolidation"),
        (archive / "Pre_projeto_Doutorado_variant.pdf", str(Path.home() / "Documents/Inscrição Doutorado/Docs/Pre_projeto_Doutorado.pdf"), "related_proposal_variant_not_requested_exact_revision"),
    ]
    for path, source, purpose in known:
        supplementary.append({"source": source, "copy": path.relative_to(ROOT).as_posix(),
                              "sha256": digest(path), "purpose": purpose})
    atomic_json(archive / "supplementary_manifest.json", supplementary)
    if failures or originals_changed:
        raise RuntimeError("Historical preservation verification failed")
    print(json.dumps({k: v for k, v in report.items()
                      if k not in {"duplicate_groups", "summary_source_checks"}}, indent=2))
    print(f"Duplicate content groups: {sum(len(p) > 1 for p in duplicates.values())}")


if __name__ == "__main__":
    main()
