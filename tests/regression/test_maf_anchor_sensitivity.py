import numpy as np
import yaml

from dse.anchors import analytic_anchors, maf13_link
from dse.environment import ROOT
from dse.problems import make_problem
from dse.spectral import decompose


def test_maf6_dominated_equivalent_anchors_change_spectral_dimension():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/maf6.yaml").read_text()))
    x, _, _ = analytic_anchors("maf6", p)
    base = p.evaluate(x, return_values_of=["F"])
    altered = x.copy()
    for i in range(7):
        altered[i, 7:] += .01 * i
    f = p.evaluate(altered, return_values_of=["F"])
    np.testing.assert_allclose(f.diagonal(), 0., atol=1e-12)
    assert decompose(base).dimensions["ceil"] == 1
    assert decompose(f).dimensions["ceil"] == 2


def test_wfg3_unused_decision_ties_do_not_change_payoff():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/wfg3.yaml").read_text()))
    x, _, _ = analytic_anchors("wfg3", p)
    other = x.copy()
    other[:, 2:14] = np.linspace(0., 1., 12) * p.xu[2:14]
    np.testing.assert_allclose(p.evaluate(x), p.evaluate(other), atol=1e-12)


def test_maf13_extra_anchors_coincide_and_other_minimizers_change_full_vectors():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/maf13.yaml").read_text()))
    x, lower, _ = analytic_anchors("maf13", p)
    f = p.evaluate(x)
    np.testing.assert_array_equal(x[3:], np.tile(x[3], (5, 1)))
    other = x.copy()
    other[0], other[1], other[2] = maf13_link(0., 0.), maf13_link(1., .5), maf13_link(0., 1.)
    alternate = p.evaluate(other)
    np.testing.assert_allclose(alternate.diagonal(), lower, atol=1e-12)
    assert not np.allclose(alternate, f)
