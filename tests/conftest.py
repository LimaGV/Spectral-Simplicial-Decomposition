"""Respect temporary study exclusions while preserving industrial/historical tests."""

import pytest
import yaml

from dse._legacy.turning import Turning
from dse.environment import ROOT


def pytest_collection_modifyitems(items):
    active = yaml.safe_load((ROOT / "configs/benchmarks.yaml").read_text())["instances"]
    metrics = yaml.safe_load((ROOT / "configs/metrics.yaml").read_text())
    industrial = {"test_dse_original_domain_total_budget_and_global_archive", "test_dse_resume_across_objective_groups"}
    for item in items:
        name = getattr(item, "originalname", None) or item.name.split("[")[0]
        if "turning" not in active and ("turning" in item.nodeid.lower() or name in industrial):
            item.add_marker(pytest.mark.skip(reason="Turning temporarily excluded from the active study; implementation/data retained"))
        if not metrics["topsis"].get("enabled", True) and "topsis" in item.nodeid.lower():
            item.add_marker(pytest.mark.skip(reason="TOPSIS excluded from references/metrics validation"))


@pytest.fixture(autouse=True)
def prevent_inactive_industrial_execution(monkeypatch):
    active = yaml.safe_load((ROOT / "configs/benchmarks.yaml").read_text())["instances"]
    if "turning" not in active:
        def forbidden(*args, **kwargs):
            raise AssertionError("An inactive industrial model must never execute in this validation")
        monkeypatch.setattr(Turning, "__init__", forbidden)
