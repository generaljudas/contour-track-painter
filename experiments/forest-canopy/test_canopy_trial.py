"""Offline tests for the canopy estimator and grass material limits."""

from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canopy_trial as trial


class CanopyTests(unittest.TestCase):
    def test_clearings_and_saplings(self):
        q = [[1., 2., 3.]]
        self.assertEqual(trial.shade(np.empty((0, 4)), q)[0], 0)
        self.assertEqual(trial.shade([[1., 2., 3., 6.]], q)[0], 0)
        self.assertEqual(trial.shade([[19., 2., 3., 20.]], q)[0], 0)

    def test_slope_and_height(self):
        source = [[2., 3., 0., 20.]]
        points = np.array([[2., 3., z] for z in (-13., 0., 12., 20.)])
        values = trial.shade(source, points)
        self.assertEqual(values[0], 0)
        self.assertGreater(values[1], values[2])
        self.assertGreater(values[2], values[3])
        self.assertEqual(values[3], 0)

    def test_translation_rotation_order_and_density(self):
        points = np.array([[0., 0., 0.], [6., 2., 3.], [9., 1., -1.]])
        grove = np.array([[0., 0., 0., 18.], [2., 3., -1., 13.], [8., 0., 2., 15.]])
        values = trial.shade(grove, points)
        self.assertTrue(np.all((values > 0.) & (values < 1.)))
        self.assertTrue(np.all(values > trial.shade(grove[:1], points)))
        np.testing.assert_allclose(values, trial.shade(
            grove[::-1, [1, 0, 2, 3]] + [1200., 3000., 240., 0.],
            points[:, [1, 0, 2]] + [1200., 3000., 240.]))

    def test_open_ground_and_transition_bound(self):
        # The first batch touches a clearing. Protection must spread two
        # hops through neighbouring points, but leave a separate stand alone.
        points = [[x, 0., 0.] for x in (-7., 0., .8, 1.6, 2.4, 9.)]
        levels = trial.levels(points, [2, 1, 1, 1, 1], [0., .95, .95, .95, .95, .95])
        np.testing.assert_array_equal(levels, [0, 1, 2, 3, 3])
        self.assertEqual(trial.GAINS[0], 1.)
        self.assertGreaterEqual(min(trial.GAINS), .88)
        self.assertTrue(np.all(np.abs(np.diff(trial.GAINS)) <= .040001))

    def test_coincident_pivots_and_exact_boundary(self):
        # Repeated brush passes share one pivot. The third component begins
        # exactly one metre from the shaded part of the mixed group.
        n = 2500
        points = np.zeros((n+1, 3))
        points[-1, 0] = 1.
        estimates = np.ones(n+1)
        estimates[0] = 0.
        np.testing.assert_array_equal(
            trial.levels(points, [n//2, n//2, 1], estimates), [0, 1, 1])
        self.assertEqual(len(trial.levels(np.empty((0, 3)), np.array([], int), [])), 0)

    def test_dense_stands_are_identical_across_query_batches(self):
        trees = np.tile([0., 0., 0., 17.], (600, 1))
        points = np.tile([15., 0., 0.], (500, 1))
        # This includes more interactions than the batch allowance.
        np.testing.assert_allclose(trial.shade(trees, points),
                                   np.full(len(points), trial.shade(trees, points[:1])[0]))

    def test_malformed_input(self):
        point = [[0., 0., 0.]]
        for tree in ([[0., 0., np.nan, 12.]], [[0., 0., 0., 0.]], point):
            with self.assertRaises(ValueError):
                trial.shade(tree, point)
        for counts, scores in (([1], [np.nan]), ([1], [1.1]), ([2], [1.]), ([0, 1], [0.])):
            with self.assertRaises(ValueError):
                trial.levels(point, counts, scores)


if __name__ == '__main__':
    unittest.main()
