"""Greece Style Fill honours survey scale and excludes steep faces."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from greece_soft_fill import _RoadProfiles, _requests, exclude_cliffs, generate_for_catalog
from ground_sampling import sample_heights
from imported_track import validate_survey_scale


class CliffTests(unittest.TestCase):
    def test_fill_keeps_flat_side_and_reports_rejections_after_softening(self):
        from project import Ground

        points = np.array([[0., 0., 0.], [50., 0., 0.], [100., 0., 0.]])
        mesh = dict(vertices=[[x, y, max(0., -2*y)] for y in (-80., 0., 80.) for x in (0., 100.)],
                    triangles=[[0, 1, 2], [1, 3, 2], [2, 3, 4], [3, 5, 4]])
        road = dict(centre=points, station=points[:, 0], road_right=[[0, 1]]*3,
                    driving_mesh=mesh, terrain={'verge': mesh})
        track = SimpleNamespace(key='lidar-0123456789ab', metadata={'source': {}}, ground=Ground(road),
                                station=points[:, 0], points=points, width=[4.2]*3, info={},
                                index=cKDTree(points[:, :2]), road=road)
        sides = ['left', 'right']
        model = dict(nearest_xy_m=1., samples=[(side, 'gentle', 20.) for side in sides]*5,
                     scale_proxy={'median': 1.})
        block = {'class': 'gentle', 'turn_sign': 1, 'counts': [('grass', side, 'near', 10) for side in sides]}
        profile = dict(assets={'grass': model}, band_bounds={'near': [15., 25.]},
                       blocks=[block])
        with patch('greece_soft_fill.load_profile', return_value=profile):
            result = generate_for_catalog(track, lambda: {'grass'}, None)
        self.assertEqual(result['stats']['rejected_cliff'], 30)
        self.assertEqual(result['stats']['asset_counts'], {'grass': 30})
        self.assertEqual(len(result['placements']), 30)
        self.assertTrue(all(row['y'] > 0 for row in result['placements']))

    def test_final_positions_use_actual_face_slope_in_both_directions(self):
        from project import Ground

        # A mild bank, a 45-degree face, reversed downhill face, diagonal cliff and flat.
        faces = []
        for i, (dx, dy) in enumerate(((0., .8), (1., 0.), (0., -2.), (.8, .8), (0., 0.))):
            x = i * 2.
            faces.append([[x, 0., 0.], [x+1, 0., dx], [x, 1., dy]])
        faces[2].reverse()
        # A flatter overlapping face must not hide the first hit.
        faces.append([[2., 0., 0.], [3., 0., 0.], [2., 1., 0.]])
        mesh = dict(vertices=np.vstack(faces), triangles=np.arange(18).reshape(-1, 3))
        ground = Ground(dict(centre=[], station=[], terrain={'verge': mesh}))
        rows = [dict(id=str(i), x=i*2+.2, y=.2, asset='tree' if i % 2 else 'grass')
                for i in range(6)]
        xy = np.array([[p['x'], p['y']] for p in rows])
        slopes = np.empty(len(rows))
        heights = sample_heights(ground, xy, grades=slopes)
        np.testing.assert_allclose(heights, sample_heights(ground, xy))
        np.testing.assert_allclose(slopes[:-1], [ground.sample(*q)[1] for q in xy[:-1]])
        self.assertTrue(np.isnan(slopes[-1]))
        self.assertEqual(exclude_cliffs(ground, rows), [rows[0], rows[4]])
        self.assertEqual(exclude_cliffs(ground, []), [])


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
