"""Audit the actual pinned author's routines, not a surrogate optimizer."""

import ast

import cloudpickle
import numpy as np
import pytest
import yaml

from dse.environment import ROOT
from dse.execution_budget import OptimizationLedger
from dse.mola import DEFAULT_SOURCE, MOLA, author_runtime, provenance
from dse.problems import make_problem


def problem(name="dtlz2"):
    return make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))


def test_adapter_preserves_exact_author_trajectory_for_complete_generations(monkeypatch):
    source = ROOT / DEFAULT_SOURCE
    provenance(source)
    # Execute the real original algorithm. Only remove its unused missing import.
    tree = ast.parse(source.read_text())
    tree.body = [n for n in tree.body if not (isinstance(n, ast.Import) and
                 any(a.name == "pandas" for a in n.names))]
    namespace = {"__file__": str(source)}
    exec(compile(tree, str(source), "exec"), namespace)
    monkeypatch.chdir(source.parent)  # required by the unpatched original
    p = problem()
    saved = np.random.get_state()
    try:
        np.random.seed(123)
        expected_x, expected_f = namespace["multi_objective_lichtenberg_algorithm"](
            lambda x: p.evaluate(x)[:3], 3, p.n_var, 10, p.xl, p.xu, .4, 2, 30, 100,
            0, lambda x: ([], []))
    finally:
        np.random.set_state(saved)
    ledger = OptimizationLedger(30)
    adapter = MOLA(p, (0, 1, 2), ledger, 10, 123)
    actual_x = adapter.evolve(30)
    np.testing.assert_array_equal(actual_x, expected_x)
    np.testing.assert_array_equal(adapter.state["REP"]["pos_fit"], expected_f)
    assert ledger.evaluations == 30 and ledger.phases["optimization_initialization"] == 10
    after = np.random.get_state()
    assert saved[0] == after[0] and saved[2:] == after[2:]
    np.testing.assert_array_equal(saved[1], after[1])


@pytest.mark.parametrize("objectives", [2, 3, 4, 8])
def test_partial_generation_objective_selection_nondominance_and_archive_limit(objectives, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # source-relative file handling, no LFND.mat in cwd
    p, ledger = problem(), OptimizationLedger(37)
    adapter = MOLA(p, range(objectives), ledger, 10, 123, archive_size=5)
    x = adapter.evolve(37)
    f = adapter.state["REP"]["pos_fit"]
    assert ledger.evaluations == 37 and ledger.individual_functions == 37 * 8
    assert 0 < len(x) <= 5 and not adapter.runtime["checkDomination"](f).any()
    assert np.all(x >= p.xl) and np.all(x <= p.xu)
    np.testing.assert_allclose(p.evaluate(x)[:, :objectives], f, rtol=0, atol=0)
    assert all(adapter.state[k].shape[0] == 7 for k in ("POS", "POS_fit", "PBEST", "PBEST_fit"))


@pytest.mark.parametrize("dimension", [2, 5, 17, 24, 27])
def test_author_figure_generation_dimensions(dimension):
    runtime = author_runtime(DEFAULT_SOURCE, np.random.RandomState(71))
    points = runtime["LA_points"](runtime["LF"], np.zeros(dimension), np.ones(dimension),
                                   np.full(dimension, .5), .7, dimension)
    assert points.shape == (7792, dimension) and np.isfinite(points).all()
    assert np.all(np.ptp(points, axis=0) > 0)
    # All lifted points except the explicitly overwritten center remain planar.
    # Preserve this author design; do not invent a higher-dimensional search.
    bulk = np.delete(points, round(len(points) / 2) - 1, axis=0)
    assert np.linalg.matrix_rank(bulk - bulk.mean(axis=0), tol=1e-9) <= 2
    assert np.linalg.matrix_rank(points - points.mean(axis=0), tol=1e-9) <= 3


def test_proven_lower_boundary_crowding_defect_and_minimal_fix():
    f = np.array([[0., 1., 1.], [1., 0., 2.], [2., 2., 0.], [1.2, 1.2, .5]])
    rep = dict(pos=np.arange(4)[:, None], pos_fit=f)
    broken = author_runtime(DEFAULT_SOURCE, np.random.RandomState(1), fix_crowding=False)
    fixed = author_runtime(DEFAULT_SOURCE, np.random.RandomState(1))
    actual_broken = broken["deleteFromRepository"]({k: v.copy() for k, v in rep.items()}, 1, 30)
    actual_fixed = fixed["deleteFromRepository"]({k: v.copy() for k, v in rep.items()}, 1, 30)
    assert 0 not in actual_broken["pos"]  # a sole lower extreme was wrongly discarded
    np.testing.assert_array_equal(actual_fixed["pos"][:, 0], [0, 1, 2])


@pytest.mark.parametrize("objectives", [2, 3, 4, 8])
def test_author_dominance_matches_independent_strict_pareto_oracle(objectives):
    runtime = author_runtime(DEFAULT_SOURCE, np.random.RandomState(5))
    f = np.random.default_rng(9).integers(0, 5, size=(40, objectives)).astype(float)
    f[1] = f[0]  # equality alone cannot establish strict dominance
    expected = np.array([any(all(a <= b) and any(a < b) for a in f) for b in f])
    np.testing.assert_array_equal(runtime["checkDomination"](f), expected)
    constant = np.ones((3, objectives))
    rep = runtime["updateGrid"](dict(pos=np.zeros((3, 2)), pos_fit=constant), 30)
    assert np.isfinite(rep["quality"]).all()
    assert not runtime["checkDomination"](constant).any()
    assert len(runtime["deleteFromRepository"](rep, 1, 30)["pos"]) == 2


def test_seed_isolation_and_serialized_state_do_not_embed_author_files():
    p = problem()
    a = MOLA(p, range(8), OptimizationLedger(37), 10, 3)
    b = MOLA(p, range(8), OptimizationLedger(37), 10, 4)
    a.advance(10)
    b.advance(10)
    snapshot = cloudpickle.dumps(a)
    assert b"def LA_points" not in snapshot and len(snapshot) < 100000
    resumed = cloudpickle.loads(snapshot)
    a.evolve(37)
    b.evolve(37)
    resumed.prepare()
    resumed.evolve(37)
    np.testing.assert_array_equal(a.state["REP"]["pos"], resumed.state["REP"]["pos"])
    assert not np.array_equal(a.state["REP"]["pos"], b.state["REP"]["pos"])
    assert resumed.problem.ledger.evaluations == 37


def test_maf9_repair_preserves_decision_fitness_association_and_physical_count():
    p = problem("maf9")
    axis = np.linspace(-5, 5, 101)
    candidates = np.stack(np.meshgrid(axis, axis), axis=-1).reshape(-1, 2)
    row = candidates[p.invalid_mask(candidates)][0].copy()
    ledger = OptimizationLedger(1)
    adapter = MOLA(p, range(8), ledger, 10, 31)
    f = adapter._fitness(row)
    assert adapter.domain_repairs == ledger.evaluations == 1
    assert not p.invalid_mask(row)[0]
    np.testing.assert_array_equal(f, p.evaluate(row, return_as_dictionary=True)["F"])
    assert adapter._constraints(row)[0][0] <= 0


def test_modified_author_source_is_rejected_before_search(tmp_path):
    source = ROOT / DEFAULT_SOURCE
    (tmp_path / "mola.py").write_text(source.read_text() + "\n# changed\n")
    (tmp_path / "LFND.mat").write_bytes(source.with_name("LFND.mat").read_bytes())
    with pytest.raises(ValueError, match="hashes"):
        provenance(tmp_path / "mola.py")
    with pytest.raises(FileNotFoundError, match="obtain_mola"):
        provenance(tmp_path / "missing.py")


@pytest.mark.parametrize("parameters", [dict(population=1), dict(archive_size=1), dict(grids=1), dict(refinement=-1)])
def test_invalid_parameters(parameters):
    arguments = dict(population=10, archive_size=100, grids=30, refinement=.4)
    arguments.update(parameters)
    with pytest.raises(ValueError):
        MOLA(problem(), range(8), OptimizationLedger(37), seed=1, **arguments)
