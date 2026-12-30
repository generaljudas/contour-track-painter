"""Ordered, bounded terrain sampling with small and dense survey fixtures."""

import gc
import unittest
import weakref
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

import ground_sampling as sampling
import numpy as np
from project import Ground, Track


def surface(triangles):
    vertices = np.asarray(triangles, dtype=float).reshape(-1, 3)
    mesh = {'vertices': vertices, 'triangles': np.arange(len(vertices)).reshape(-1, 3)}
    return Ground({'centre': [], 'station': [], 'terrain': {'ground': mesh}})


def query(ground, points):
    grade = np.empty(len(points))
    grad = np.empty((len(points), 2))
    z = sampling.sample_heights(ground, points, grades=grade, gradients=grad)
    return np.column_stack((z, grade, grad))


class RoadProjections(unittest.TestCase):
    def test_batch_agrees_with_independent_anchor_on_both_arms(self):
        from scipy.spatial import cKDTree

        road = Track.__new__(Track)
        road.points = np.array([[0, 0, 0], [7, 0, .3], [15, .5, .7],
                                [17, 3, 1], [14, 6, 1.3], [3, 6., 2]])
        road.station = np.r_[0., np.cumsum(np.linalg.norm(np.diff(road.points, axis=0), axis=1))]
        road.width = np.array([3.5, 4, 5, 7, 5, 4])
        right = np.gradient(road.points[:, :2], axis=0)[:, [1, 0]]*[-1, 1]
        road.road = {'road_right': (right / np.linalg.norm(right, axis=1)[:, None]).tolist()}
        road.index = cKDTree(road.points[:, :2])
        road.ground = surface([[[0, -10, 1], [30, -10, 10], [0, 30, 5]]])
        xy = np.vstack((road.points[:, :2], [[3., 3.], [7., 3.], [24., 2.]],
                        np.random.default_rng(7).uniform((-5,-5), (24,12.), (4200,2))))
        expected = [road.anchor(*point)[:3] for point in xy]
        np.testing.assert_array_equal(road._road_projections(xy), expected)


class SamplingTests(unittest.TestCase):
    def test_edges_overlaps_misses_and_reversed_winding(self):
        ground = surface([
            [[-4, -4, 99], [4, 4, 99], [0, 0, 99]],  # degenerate
            [[-4, -4, 7], [-4, 4, 3], [4, -4, 9]],
            [[-4, -4, 70], [4, -4, 70], [-4, 4, 70]],
            [[4, -4, 15], [4, 4, 15], [-4, 4, 15]],
        ])
        xy = np.array([[-4., -4.], [-2., -2.], [0., 0.], [-4., 4.], [4., -4.],
                       [1., 0.], [4., 4.], [4.00000001, 4.], [-100., 0.]])
        expect = query(ground, xy)
        np.testing.assert_array_equal(expect[:7, 0], [7, 6.5, 6, 3, 9, 15, 15])
        np.testing.assert_allclose(expect[:5, 1], np.hypot(.25, -.5))
        np.testing.assert_array_equal(expect[:5, 2:], [[.25, -.5]] * 5)
        self.assertTrue(np.isnan(expect[7:]).all())
        self.assertNotIn(ground.index, sampling._CACHE)
        # More than one query block, with repeats on both native and detail cell edges.
        actual = query(ground, np.tile(xy, (3700, 1)))
        self.assertIsNotNone(sampling._CACHE[ground.index])
        np.testing.assert_array_equal(actual, np.tile(expect, (3700, 1)))
        np.testing.assert_array_equal(sampling.sample_heights(ground, xy), expect[:, 0])

    def test_first_face_in_source_order_wins_across_splits(self):
        triangle = [[0., 0., 1.], [2., 0., 1.], [0., 2., 1.]]
        ground = surface([triangle] + [(np.asarray(triangle) + [0, 0, 9]).tolist()] * 1050)
        np.testing.assert_array_equal(query(ground, np.full((133, 2), .5))[:, 0], 1.)
        self.assertIsNone(sampling._detail(ground.index))
        # A non-engine adapter can provide a different order.
        source = ground.index
        ground.index = SimpleNamespace(low=source.low, high=source.high, large=[], cell_size=16.,
                                       cells={(0, 0): [1, 0]})
        np.testing.assert_array_equal(query(ground, np.zeros((2100, 2)))[:, 0], 10.)

    def test_large_triangles_merge_with_local_faces_in_index_order(self):
        local = [[0, 0, 3], [1, 0, 3], [0, 1, 3]]
        large = [[-1000, -1000, 8], [2000, -1000, 8], [-1000, 2000, 8]]
        xy = np.tile([[.1, .2], [16., 16.], [4000., 4000.]], (700, 1))
        for faces, expected in (([large, local], 8.), ([local, large], 3.)):
            ground = surface(faces)
            self.assertEqual(len(ground.index.large), 1)
            actual = query(ground, xy)
            np.testing.assert_array_equal(actual[:, 0], np.tile([expected, 8., np.nan], 700))
            self.assertIsNone(sampling._CACHE[ground.index])

    def test_parallel_lookup_and_limits(self):
        ground = surface([[[0, 0, 9], [5, 0, 11], [0, 5, 10]]])
        points = np.random.default_rng(42).uniform(-2, 6, (5000, 2))
        with patch.object(sampling, '_MAX_REFERENCES', 1):
            self.assertIsNone(sampling._detail(ground.index))
        with ThreadPoolExecutor(4) as pool:
            blocks = list(pool.map(lambda _: query(ground, points), range(4)))
        for block in blocks[1:]:
            np.testing.assert_array_equal(blocks[0], block)
        for p, row in zip(points[:30], blocks[0]):
            hit = ground.sample(*p)
            if hit is None:
                self.assertTrue(np.isnan(row).all())
            else:
                np.testing.assert_allclose(row[:2], hit)
        self.assertEqual(query(ground, points[:0]).shape, (0, 4))
        reference = weakref.ref(ground.index)
        ground = None
        gc.collect()
        self.assertIsNone(reference())

    def test_many_queries_in_a_single_overlapping_bin(self):
        triangle = [[0., 0., 5.], [2., 0., 4.], [0., 2., 9.]]
        ground = surface([triangle] * 17)
        xy = np.tile([[.25, 1.], [1., .25]], (16384, 1))
        actual = query(ground, xy)
        self.assertIsNotNone(sampling._CACHE[ground.index])
        np.testing.assert_array_equal(actual[:, 0], np.tile([6.875, 5.], 16384))
