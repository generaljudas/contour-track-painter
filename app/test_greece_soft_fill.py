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


class SectionTests(unittest.TestCase):
    def test_balance_keeps_identity_and_does_not_thin_scrub_or_trees(self):
        from greece_sections import balance
        names = ['Debri01', 'FieldGrass', 'DryStraw', 'Boxthorn', 'Tree']
        rows = [dict(asset='/Grass/SM_' + name, id=(i, name), scale=1.2)
                for i in range(1000) for name in names]
        kept = balance(rows)
        self.assertEqual(kept, balance(rows))
        counts = [sum(p['asset'].endswith(name) for p in kept) for name in names]
        self.assertTrue(200 < counts[0] < 280)
        self.assertTrue(all(710 < count < 810 for count in counts[1:3]))
        self.assertEqual(counts[3:], [1000, 1000])
        ids = {p['id'] for p in kept}
        self.assertEqual(kept, [p for p in rows if p['id'] in ids])
        self.assertEqual(balance(rows[:1]), rows[:1])

    def test_automation_defaults_to_sections_and_requires_a_boolean(self):
        from automation import dispatch
        from unittest.mock import patch
        params = dict(stage='lidar-0123456789ab', revision='test')
        with patch('greece_fill_jobs.start') as start:
            dispatch('greece_fill.start', params)
            start.assert_called_once_with(params['stage'], 'test', sections=True)
            dispatch('greece_fill.start', dict(params, sections=False))
            start.assert_called_with(params['stage'], 'test', sections=False)
        for invalid in (0, 1, None, 'false'):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'selection'):
                dispatch('greece_fill.start', dict(params, sections=invalid))

    def test_independent_continuous_slopes(self):
        from greece_sections import section_fields
        station = np.arange(0., 2000., 2.)
        left, right = [section_fields(station, np.full(len(station), side), 0., 2000., 88)
                       for side in (-1, 1)]
        self.assertLess(abs(np.corrcoef(left[0], right[0])[0, 1]), .8)
        self.assertGreater(np.ptp(left[0]), .4)
        self.assertLess(np.max(abs(np.diff(left))), .03)
        np.testing.assert_array_equal(left, section_fields(station, -np.ones(len(station)), 0., 2000., 88))

    def test_enrichment_rejects_voids_crowding_and_large_footprints(self):
        from greece_sections import enrich
        def positions(s, side, d):
            return np.c_[s, side*d], np.where(s > 220, -np.inf, d-3)
        road = SimpleNamespace(start=0., end=400., scale=1., positions=positions)
        asset = '/Trees/SM_Boxthorn03'
        eligible = {asset: dict(scale_proxy=dict(median=1.))}
        initial = [dict(x=22., y=40.)]
        rows = enrich(road, initial, eligible, {asset: 3.})
        self.assertTrue(rows)
        self.assertEqual(rows, enrich(road, initial, eligible, {asset: 3.}))
        self.assertEqual(initial, [dict(x=22., y=40.)])
        self.assertEqual(len({p['id'] for p in rows}), len(rows))
        xy = np.array([[p['x'], p['y']] for p in rows])
        self.assertTrue(np.all(xy[:, 0] <= 220))
        self.assertTrue(np.all(abs(xy[:, 1]) >= 20))
        self.assertGreaterEqual(np.linalg.norm(xy-[22., 40.], axis=1).min(), 3.)
        self.assertGreaterEqual(cKDTree(xy).query(xy, k=2)[0][:, 1].min(), 1.65)
        self.assertEqual(enrich(road, initial, eligible, {asset: 90.}), [])
        self.assertEqual(enrich(road, initial, {}, {}), [])


if __name__ == '__main__':
    unittest.main()
