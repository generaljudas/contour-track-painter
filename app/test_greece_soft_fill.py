"""Uniform survey scale changes the fill area and keeps physical spacing."""
import unittest
from types import SimpleNamespace

import numpy as np
from scipy.spatial import cKDTree

from greece_soft_fill import _RoadProfiles, _requests
from imported_track import validate_survey_scale


class SurveyScaleTests(unittest.TestCase):
    def test_bad_scale_is_rejected(self):
        for value in (True, None, '1.15', 0, -1, float('nan'), float('inf'), 10**400):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_survey_scale(value)
        self.assertEqual(validate_survey_scale(1.15), 1.15)

    def test_scaled_profiles_use_ground_distance_in_both_passes(self):
        points = np.array([[0., 0., 0.], [100., 0., 0.], [200., 0., 0.]])
        mesh = dict(vertices=[[0, -100, 0], [200, -100, 0], [0, 100, 0], [200, 100, 0]],
                    triangles=[[0, 1, 2], [1, 3, 2]])
        track = SimpleNamespace(station=points[:, 0], points=points, width=[4.2] * 3, info={},
                                index=cKDTree(points[:, :2]),
                                road=dict(centre=points, station=points[:, 0], road_right=[[0, 1]] * 3,
                                          driving_mesh=mesh, terrain={'verge': mesh}))
        road = _RoadProfiles(track, 1.15)
        self.assertAlmostEqual(road.maximum_distance, 82.8)
        stations, sides, distances = np.array([100.]), np.array([1]), np.array([82.])
        for soften in (False, True):
            xy = road._continuous_offset(stations, sides, distances, soften=soften)
            np.testing.assert_allclose(xy, [[100., 82.]])
        road.check = lambda xy, *args, **kwargs: np.ones(len(xy))
        no_shift = SimpleNamespace(normal=lambda *args: np.zeros(len(distances)))
        shifted, _, _ = road.softened(np.array([[100., 82.]]), no_shift)
        np.testing.assert_allclose(shifted, [[100., 82.]])

    def test_wider_blocks_add_plants_and_scale_lateral_positions(self):
        profile = dict(band_bounds={'far': [45., 70.]}, blocks=[
            {'class': 'gentle', 'turn_sign': 1, 'counts': [('grass', 'right', 'far', 200)]},
        ])
        eligible = {'grass': dict(nearest_xy_m=1., samples=[('right', 'gentle', 60.)] * 5)}
        for scale, expected in ((1., 200), (1.15, 230)):
            with self.subTest(scale=scale):
                road = SimpleNamespace(start=0., end=50., window=None, heading=lambda _: 0.,
                                       maximum_distance=72. * scale, scale=scale)
                requests = list(_requests(profile, road, eligible, np.random.default_rng(12)))
                _, _, station, distance = requests[0]
                self.assertEqual(len(requests), 1)
                self.assertEqual(len(station), expected)
                np.testing.assert_allclose(distance, 60. * scale)


if __name__ == '__main__':
    unittest.main()
