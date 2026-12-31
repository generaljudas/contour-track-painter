"""Unit coverage for the installed surface check without game data."""
from collections import Counter
import unittest

import numpy as np

from desert_check import check_lane, check_rim, check_stones, selected


class Plane:
    def offsets(self, points, gaps):
        gaps[:] = points[:, 2] - points[:, 0] * .5
        gaps[points[:, 1] < 0] = np.nan


class SurfaceTests(unittest.TestCase):
    def test_active_patches_consume_one_flag_each_across_components(self):
        matrices = np.tile(np.eye(4), (4, 1, 1))
        matrices[:, 3, 0] = np.arange(4)
        matrices[1, :3, :3] = 0
        flags = iter([False, True, False])
        np.testing.assert_array_equal(selected(matrices[:3], flags), matrices[2:3])
        self.assertEqual(len(selected(matrices[3:], flags)), 0)
        self.assertIsNone(next(flags, None))
        with self.assertRaises(ValueError):
            selected(matrices, iter([True]))

    def test_readback_checks_transformed_points_in_metres(self):
        matrix = np.eye(4)[None]
        matrix[0, 3, :3] = [100., 0., 100.]
        matrix[0, 0, 0] = 2.
        contacts = np.array([[.1, 0., .104], [.1, 0., .105], [0., -1., 0.]])
        result = Counter()
        check_stones(Plane(), matrix, np.array([100., 0., 0.]), contacts, result)
        self.assertEqual(result["off_surface_anchors"], 0)
        self.assertEqual(result["floating_stones"], 1)
        self.assertEqual(result["missing"], 1)
        self.assertEqual(result["contact_samples"], 3)
        self.assertEqual(result["max_gap_mm"], 5.)
        check_stones(Plane(), matrix, np.zeros(3), contacts, result)
        self.assertEqual(result["off_surface_anchors"], 1)

    def test_buried_apron_and_rim_probes_reserve_the_lane(self):
        result = Counter()
        vertices = np.array([[0., -1., -.08], [.5, -.7, -.05]])
        edge = np.array([[0., -.4, -.08]])
        check_lane(Plane(), vertices, edge, np.zeros(3), np.eye(3), result)
        self.assertEqual(result["rock_lane_contacts"], 0)
        # Only a rim sample crosses the driving boundary after translation.
        check_lane(Plane(), vertices, edge, np.array([0., .5, 0.]), np.eye(3), result)
        self.assertEqual(result["rock_lane_contacts"], 1)
        self.assertEqual(result["rock_lane_samples"], 6)
        with self.assertRaises(ValueError):
            check_lane(Plane(), vertices, edge, np.full(3, np.nan), np.eye(3), result)

    def test_rims_must_stay_under_visible_ground(self):
        result = Counter()
        edge = np.array([[0., 0., -.02], [.125, 0., .0625]])
        check_rim(Plane(), edge, np.array([0., 0., -.01]), np.eye(3), result)
        self.assertEqual(result["min_rim_depth_mm"], 10.)
        self.assertEqual(result["exposed_edges"], 0)
        check_rim(Plane(), edge, np.zeros(3), np.eye(3), result)
        self.assertEqual(result["min_rim_depth_mm"], 0.)
        self.assertEqual(result["exposed_edges"], 1)
        self.assertEqual(result["faces"], 2)
        self.assertEqual(result["rim_samples"], 4)
