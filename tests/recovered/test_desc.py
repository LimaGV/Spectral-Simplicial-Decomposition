import pytest
from dse._legacy.turning import DATA
pytestmark = pytest.mark.skipif(not DATA.exists(), reason="local recovered industrial CCD unavailable")
import itertools
import unittest

import numpy as np
import yaml
from moocore import is_nondominated
from pymoo.util.ref_dirs import get_reference_directions

from dse._legacy.desc import CoverSearch, best_cover, build_geometry, design, scalable_cover
from dse._legacy.experiment import CONFIG, optimize
from dse._legacy.spectral import decompose, intersection_margin
from dse._legacy.turning import RADIUS, Turning, quadratic_anchor, turning_anchors


class CoverTests(unittest.TestCase):
    def test_segment_intersection_margin(self):
        left = np.array([[0.], [10.]])
        self.assertAlmostEqual(intersection_margin(left, np.array([[4.], [5.]])), 5 / 11)
        self.assertAlmostEqual(intersection_margin(left, np.array([[9.], [11.]])), 1 / 12)
        self.assertEqual(intersection_margin(left, np.array([[10.], [11.]])), 0.)

    def test_branch_and_bound_equals_independent_enumeration(self):
        z = np.random.default_rng(16).normal(size=(7, 2))
        geometry = build_geometry(z)
        search = CoverSearch(geometry)
        for q in (2, 3, 4):
            brute = {
                ids for ids in itertools.combinations(range(len(geometry.subsets)), q)
                if len(set().union(*(set(geometry.subsets[i]) for i in ids))) == len(z)
                and all(geometry.margins[i, j] <= 1e-8 for i, j in itertools.combinations(ids, 2))
            }
            actual = list(search.covers(q))
            self.assertEqual(len(actual), len(brute))
            self.assertEqual(set(actual), brute)

    def test_lower_bound_may_require_increasing_q(self):
        z = np.array([[0, 0], [1, 0], [2, 0], [3, 0], [4, 0], [2, 1]], dtype=float)
        geometry = build_geometry(z)
        arms, _, certificate = design(geometry, z)
        self.assertEqual(geometry.lower_bound, 2)
        self.assertEqual(certificate["q_optimal"], 3)
        self.assertEqual(len(arms["C"]), 3)
        self.assertEqual(certificate["redundancy"], 3)

    def test_infeasible_duplicate_extreme(self):
        z = np.array([[0.], [0.], [1.], [2.]])
        geo = build_geometry(z)
        arms, _, certificate = design(geo, z)
        self.assertEqual(certificate["status"], "infeasible")
        self.assertFalse(arms["C"])
        self.assertTrue(arms["D"])
        self.assertEqual(scalable_cover(z, candidate_limit=1)["status"], "unknown")

    def test_turning_global_selection_and_tolerances(self):
        x, f, *_ = turning_anchors(Turning(), "canonical")
        self.assertTrue(np.all(np.linalg.norm(x, axis=1) <= RADIUS + 1e-10))
        self.assertTrue(is_nondominated(f).all())
        spec = decompose(f)
        self.assertEqual(spec.dimensions["ceil"], 2)
        geo = build_geometry(spec.project(2))
        for tolerance in (1e-9, 1e-8, 1e-7, 1e-6):
            search = CoverSearch(geo, tolerance)
            pool = search.minimum()
            self.assertEqual(len(pool), 50)
            ids = best_cover(pool, geo.edges)
            self.assertEqual([geo.subsets[i] for i in ids],
                             [(0, 3, 5), (1, 4, 7), (2, 5, 6)])


class TurningTests(unittest.TestCase):
    def test_trust_region_hard_case(self):
        coefficient = np.array([0., 0., 1., 0., -2., 1., 1., 0., 0., 0.])
        opt, multiplier, residual, multiple = quadratic_anchor(coefficient, RADIUS)
        self.assertTrue(multiple)
        self.assertAlmostEqual(multiplier, 4.)
        self.assertLess(residual, 1e-12)
        self.assertAlmostEqual(np.linalg.norm(opt), RADIUS)
        other, *_ = quadratic_anchor(coefficient, RADIUS, -1)
        self.assertAlmostEqual(opt[0], -other[0])

    def test_three_optimizers_preserve_turning_ball_and_budget(self):
        class CountedTurning(Turning):
            evaluations = 0

            def _evaluate(self, x, out, *args, **kwargs):
                self.evaluations += len(x)
                super()._evaluate(x, out, *args, **kwargs)

        cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
        cfg["population"] = 12
        dirs = {3: get_reference_directions("energy", 3, 12, seed=11, n_max_iter=30)}
        for algorithm in cfg["algorithms"]:
            p = CountedTurning()
            result = optimize(p, (0, 1, 3), algorithm, {59, 95}, 37, cfg, dirs)
            self.assertEqual(p.evaluations, 95)
            for x, *_ in result.values():
                self.assertEqual(len(x), 12)
                self.assertTrue(np.all(p.evaluate(x, return_values_of=["G"]) <= 1e-12))


if __name__ == "__main__":
    unittest.main()
