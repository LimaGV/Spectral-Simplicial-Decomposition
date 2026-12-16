"""Respect temporary study exclusions while preserving industrial/historical tests."""

import os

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
        if os.environ.get("DSE_VALIDATE_WITHOUT_MOLA") == "1" and "mola" in item.nodeid.lower() and item.get_closest_marker("adaptive_mola_pilot") is None:
            item.add_marker(pytest.mark.skip(reason="MOLA execution explicitly excluded from evolutionary performance validation"))
        if os.environ.get("DSE_VALIDATE_WITHOUT_NBI") == "1" and (
                "nbi" in item.nodeid.lower() or name in {
                    "test_all_four_algorithms_full_and_dse_share_exactly_one_frozen_payoff",
                    "test_new_problems_full_dse_all_algorithms_use_same_frozen_payoff"}):
            item.add_marker(pytest.mark.skip(reason="NBI execution explicitly excluded from MOLA validation"))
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


@pytest.fixture(autouse=True)
def prevent_excluded_nbi_execution(monkeypatch):
    if os.environ.get("DSE_VALIDATE_WITHOUT_NBI") == "1":
        def forbidden(*args, **kwargs):
            raise AssertionError("NBI must not execute during the MOLA validation")
        monkeypatch.setattr("dse.runner.solve", forbidden)
        monkeypatch.setattr("dse.nbi.solve", forbidden)


@pytest.fixture(autouse=True)
def prevent_excluded_mola_execution(monkeypatch, request):
    if os.environ.get("DSE_VALIDATE_WITHOUT_MOLA") == "1" and request.node.get_closest_marker("adaptive_mola_pilot") is None:
        def forbidden(*args, **kwargs):
            raise AssertionError("MOLA must not execute during evolutionary performance validation")
        monkeypatch.setattr("dse.mola.MOLA.__init__", forbidden)
