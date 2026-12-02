import unittest
from pathlib import Path

import numpy as np
import yaml
from moocore import hypervolume, igd_plus, is_nondominated
from pymoo.indicators.igd_plus import IGDPlus
from pymoo.util.ref_dirs import get_reference_directions

from dse._legacy.experiment import coverage, optimize, split_budget
from dse._legacy.problems import anchors, intervals7, problem_for, reference
from dse._legacy.spectral import best_subset, decompose, interiors_overlap, sequential_simplexes, simplex_scores

CONFIG = yaml.safe_load(Path(__file__).with_name("experiment_config.yaml").read_text(encoding="utf-8"))


class GeometryTests(unittest.TestCase):
    def test_zero_spectrum(self):
        spectrum = decompose(np.full((4, 4), 17.))
        self.assertEqual(spectrum.rank, 0)
        self.assertTrue(spectrum.constant.all())
        self.assertEqual(spectrum.dimensions, {})

    def test_distance_at_full_rank_and_lexicographic_ties(self):
        spectrum = decompose(np.eye(8))
        self.assertEqual(spectrum.dimensions["ceil"], 7)
        projected, _ = simplex_scores(spectrum.project(7), 2)
        original, scores = simplex_scores(spectrum.normalized, 2)
        np.testing.assert_allclose(projected, original, atol=1e-12)
        self.assertEqual(best_subset(scores), (0, 1))
        self.assertEqual(len(sequential_simplexes(spectrum.project(2),
                                                simplex_scores(spectrum.project(2), 3)[1], 4)[0]), 4)

    def test_interiors_touch_or_overlap_in_multiple_dimensions(self):
        for d in range(1, 8):
            points = np.vstack((np.zeros((1, d)), np.eye(d)))
            tangent = points.copy()
            tangent[-1, -1] = -1
            self.assertFalse(interiors_overlap(points, tangent))
            self.assertFalse(interiors_overlap(points, tangent + 3))
            self.assertTrue(interiors_overlap(points, .5 * points + .1 / d))


class ExperimentTests(unittest.TestCase):
    def test_analytic_bounds_and_reference(self):
        config = dict(CONFIG, reference_power=8, dtlz5_candidates_power=14)
        for family in config["dtlz"]:
            for m in config["objectives"]:
                name = f"{family}-m{m}"
                p = problem_for(name, config)
                for policy in ("canonical", "shared"):
                    x, payoff, ideal, evaluations, *_ = anchors(name, p, policy)
                    np.testing.assert_allclose(payoff.diagonal(), ideal, atol=1e-10)
                    self.assertTrue(((x >= 0) & (x <= 1)).all())
                    self.assertEqual(evaluations, p.n_obj)
                ref = reference(name, p, config)
                self.assertTrue((ref["nadir"] > ref["ideal"]).all())
                np.testing.assert_allclose(ref["F"], p.evaluate(ref["X"]), atol=1e-10)
                if family == "dtlz7":
                    intervals = intervals7()
                    self.assertLess(intervals[0][1], intervals[1][0])
                    for column in ref["F"][:, :-1].T:
                        self.assertTrue(np.logical_or.reduce(
                            [(column >= low - 1e-12) & (column <= high + 1e-12)
                             for low, high in intervals]).all())
                    self.assertTrue(is_nondominated(ref["F"]).all())
                elif family == "dtlz5":
                    self.assertGreater(ref["off_arc_nd_candidates"], 0)

    def test_budget_and_snapshot_equivalence(self):
        self.assertEqual(split_budget(101, 3), (34, 34, 33))
        p = problem_for("dtlz2-m5", CONFIG)
        config = dict(CONFIG, population=12)
        directions = {3: get_reference_directions("energy", 3, 12, seed=11, n_max_iter=30)}
        for algorithm in CONFIG["algorithms"]:
            timeline = optimize(p, (0, 1, 2), algorithm, {24, 29, 48}, 541, config, directions)
            solo = optimize(p, (0, 1, 2), algorithm, {29}, 541, config, directions)
            np.testing.assert_array_equal(timeline[29][0], solo[29][0])
            self.assertEqual(timeline[48][0].shape, (12, p.n_var))

    def test_indicators_and_dominance(self):
        points = np.array([[.2, .5], [.5, .2]])
        target = np.array([[.2, .4], [.4, .2]])
        self.assertAlmostEqual(hypervolume(points, ref=1.), .55)
        self.assertAlmostEqual(igd_plus(points, ref=target), IGDPlus(target)(points))
        self.assertEqual(coverage(target, points), 1.)
        self.assertEqual(coverage(points, target), 0.)


if __name__ == "__main__":
    unittest.main()
