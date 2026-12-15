import importlib.util
import json
import shutil
from unittest.mock import patch

import yaml

from dse.environment import ROOT


def test_rebuild_reports_from_public_artifacts_without_raw_files_or_model_queries(tmp_path):
    source = importlib.util.spec_from_file_location(
        "adaptive_public_replay", ROOT / "scripts/prepare_adaptive_dsc.py"
    )
    driver = importlib.util.module_from_spec(source)
    source.loader.exec_module(driver)
    original = ROOT / "reports/validation/adaptive_dsc"
    shutil.copyfile(original / "candidate_audit.csv", tmp_path / "candidate_audit.csv")
    validation = json.loads((original / "dtlz1_validation.json").read_text())
    assert not (tmp_path / "raw").exists()
    with (
        patch.object(driver, "REPORT", tmp_path),
        patch.object(driver, "validate_dtlz1", return_value=validation),
        patch.object(driver, "prepare", side_effect=AssertionError("must reuse frozen payoffs")),
        patch(
            "dse.budget.Ledger.evaluate",
            side_effect=AssertionError("replay cannot evaluate a model"),
        ),
        patch("sys.argv", ["prepare_adaptive_dsc.py", "--use-cached-external-oracle"]),
    ):
        driver.main()
    assert not (tmp_path / "raw").exists()
    assert (tmp_path / "summary.md").is_file()
    details = json.loads((tmp_path / "benchmark_details.json").read_text())
    assert len(details) == 8
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    assert not protocol["campaign_enabled"]
    assert (tmp_path / "candidate_audit.csv").read_bytes() == (
        original / "candidate_audit.csv"
    ).read_bytes()
