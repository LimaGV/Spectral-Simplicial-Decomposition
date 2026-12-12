import numpy as np
import pytest
import yaml

from dse.anchors import analytic_anchors, maf13_link
from dse.budget import BudgetExhausted, Ledger
from dse.environment import ROOT
from dse.problems import anchor_decisions, make_problem
from dse.spectral import decompose


@pytest.mark.parametrize("name", ["wfg3", "maf6", "maf8", "maf9", "maf13"])
def test_eight_certified_feasible_anchors_and_exact_payoff_accounting(name):
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    problem = make_problem(spec)
    ledger = Ledger(8)
    x, payoff, details = anchor_decisions(name, problem, ledger)
    _, lower, _ = analytic_anchors(name, problem)
    assert x.shape == (8, problem.n_var) and payoff.shape == (8, 8)
    np.testing.assert_allclose(payoff.diagonal(), lower, atol=1e-12)
    assert ledger.evaluations == 8 and ledger.individual_functions == 64
    assert ledger.solver_calls == 0 and ledger.phases == {"payoff": 8}
    assert all(d["global_certificate"] and d["feasible"] for d in details)
    with pytest.raises(BudgetExhausted):
        anchor_decisions(name, problem, ledger)
    x2, p2, _ = anchor_decisions(name, problem, Ledger(8))
    np.testing.assert_array_equal(x, x2)
    np.testing.assert_array_equal(payoff, p2)
    a, b = decompose(payoff), decompose(p2)
    np.testing.assert_array_equal(a.singular, b.singular)
    np.testing.assert_array_equal(a.basis, b.basis)


def test_maf13_jensen_bound_and_attainment_for_all_five_extra_objectives():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/maf13.yaml").read_text()))
    witness = maf13_link(0., .5)
    f = p.evaluate(witness, return_values_of=["F"])
    np.testing.assert_allclose(f[3:], 1 / 16, atol=1e-15)
    # Algebraic lower-bound reduction is increasing in u on [0,1].
    u = np.linspace(0, 1, 1001)
    assert np.all(1 - 5 * (1 - u)**4 / 16 > 0)
    assert np.all(u + (1 - u)**5 / 16 >= 1 / 16)


def test_maf9_minimum_norm_tie_rule_and_infinite_equivalent_minimizers():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/maf9.yaml").read_text()))
    x, _, _ = analytic_anchors("maf9", p)
    tangent = np.roll(p.vertices, -1, axis=0) - p.vertices
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    far = x + 100 * tangent
    assert not p.invalid_mask(far).any()
    base = p.evaluate(x, return_values_of=["F"])
    other = p.evaluate(far, return_values_of=["F"])
    np.testing.assert_allclose(other.diagonal(), 0., atol=1e-12)
    assert np.all(np.linalg.norm(x, axis=1) < np.linalg.norm(far, axis=1))
    assert np.all(base <= other + 1e-10)
    assert np.all(np.any(base < other - 1e-8, axis=1))
