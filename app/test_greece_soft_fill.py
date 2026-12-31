"""Greece Style Fill honours survey scale and excludes steep faces."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from greece_soft_fill import _RoadProfiles, exclude_cliffs, generate_for_catalog
from ground_sampling import sample_heights
from imported_track import validate_survey_scale


class DesertTests(unittest.TestCase):
    def test_stone_budget_preserves_other_families_and_order_independent_ids(self):
        from habitat import shoulder_gravel
        names = ['/rocks/SM_PebblesMerge_02', '/rocks/SM_PebblesMerge_00',
                 '/rocks/SM_PebblesMerge_01', '/foliage/SM_HighGrass_01']
        points = np.random.default_rng(238).random((400, 10))
        points[:, 2] = np.repeat(np.arange(4), 100)
        points[:, 5] = np.tile((np.arange(100)+.5)/100, 4)
        copy = points.copy()
        kept = shoulder_gravel(points, names)
        np.testing.assert_array_equal(np.bincount(kept[:, 2].astype(int)), [41, 34, 100, 100])
        np.testing.assert_array_equal(kept, shoulder_gravel(points[::-1], names)[::-1])
        np.testing.assert_array_equal(kept[-200:], copy[-200:])
        np.testing.assert_array_equal(points, copy)
        self.assertEqual(shoulder_gravel(points[:0], names).shape, (0, 10))

    def test_clearance_limits_grass_only_near_road(self):
        from habitat import clear_sightlines
        points = np.array([[0., y, j, 1.7] for y, j in [(1, 0), (4, 0), (13, 0), (1, 1)]])
        road = SimpleNamespace(_project=lambda xy, **kw: (None, None, None, xy[:, 1]))
        result = clear_sightlines(points, ['/grass/SM_HighGrass_01', 'tree'], road)
        self.assertTrue((result[:2, 3]*1.61 <= .29).all())
        np.testing.assert_equal(result[2:, 3], [1.7, 1.7])

    def test_short_tufts_only_on_rising_banks(self):
        from habitat import bank_grass, GRASS_HEIGHT, CLUMP, STRAW
        from ground_contact import FIELD_GRASS
        points = np.array([[0., 0., 0.], [60., 0., 0.], [120., 0., 0.]])
        track = SimpleNamespace(ground=None, info={}, station=points[:, 0], points=points,
                                index=cKDTree(points[:, :2]), width=[5.]*3,
                                road=dict(road_right=[[0, 1]]*3))
        road = _RoadProfiles(track, measure=False)
        grass = [CLUMP, STRAW, FIELD_GRASS]

        def heights(ground, xy, grades):
            grades[:] = np.where(xy[:, 0] > 95., .99, .47)
            return xy[:, 1] * grades

        with patch('habitat.sample_heights', heights):
            rows = bank_grass(road, grass, [[17., 6.]], 'test-')
            self.assertEqual(rows, bank_grass(road, grass, [[17., 6.]], 'test-'))
            self.assertFalse(bank_grass(road, [STRAW], [], 'test-'))
        self.assertGreater(len(rows), 40)
        self.assertEqual(len(set(r['id'] for r in rows)), len(rows))
        for row in rows:
            self.assertLess(row['x'], 95.)
            self.assertGreater(row['y'], 2.5+.75)
            self.assertGreater(np.hypot(row['x']-17., row['y']-6.), .38)
            size = row['scale']*GRASS_HEIGHT[row['asset'].rsplit('/', 1)[-1]]
            self.assertLessEqual(size, .29 if row['y'] <= 8. else .52)

    def test_limestone_only_at_foot_of_uphill_cuts(self):
        from habitat import cut_banks
        points = np.array([[0., 0., 0.], [50., 0., 0.], [100., 0., 0.]])
        track = SimpleNamespace(ground=None, info={}, station=points[:, 0], points=points,
                                index=cKDTree(points[:, :2]), width=[5.]*3,
                                road=dict(road_right=[[0, 1]]*3))
        road = _RoadProfiles(track, measure=False)

        def heights(ground, xy, grades):
            grades[:] = np.select([xy[:, 0] < 15., xy[:, 0] < 50.], [1., .45], .1)
            return xy[:, 1]

        with patch('habitat.sample_heights', heights):
            rows = cut_banks(road, list('ACDF'), [[22., 8.]], 'test-')
        self.assertGreater(len(rows), 20)
        for row in rows:
            self.assertGreaterEqual(row['x'], 15.)
            self.assertLess(row['x'], 50)
            self.assertLessEqual(row['scale'], 1.45)
            self.assertGreater(row['y'], 2.5+.55+.38*row['scale'])
            self.assertGreater(np.hypot(row['x']-22., row['y']-8.), .65+.38*row['scale'])

    def test_skyline_bands_and_grade(self):
        from desert_skyline import candidates
        points = np.array([[0., 0., 0.]])
        track = SimpleNamespace(points=points, index=cKDTree(points[:, :2]))
        def heights(ground, xy, gradients=None):
            if gradients is not None:
                gradients[:] = (xy[:, :1] < 0.)
            return np.ones(len(xy))
        xy = np.column_stack([np.arange(-1500., 1500.), np.zeros(3000)])
        with patch('desert_skyline.lattice', return_value=xy), patch('desert_skyline.sample_heights', heights):
            for plane, start in [(True, 650), (False, 275)]:
                rows = candidates(track, None, plane)
                self.assertEqual(rows, candidates(track, None, plane))
                self.assertGreater(len(rows), 10)
                for row in rows:
                    self.assertTrue(start < row['position'][0] < 1500)
                    self.assertAlmostEqual(np.linalg.det(row['axes']), 1.)


class CliffTests(unittest.TestCase):
    def test_fill_keeps_only_flat_side_and_repeats_deterministically(self):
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
            self.assertEqual(result, generate_for_catalog(track, lambda: {'grass'}, None))
        self.assertGreater(result['stats']['rejected_cliff'], 0)
        self.assertGreater(len(result['placements']), 10)
        self.assertEqual(result['stats']['asset_counts'], {'grass': len(result['placements'])})
        self.assertEqual(len({p['id'] for p in result['placements']}), len(result['placements']))
        self.assertTrue(all(p['id'].startswith('greece-soft-fill-v2-s-') for p in result['placements']))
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

    def test_scaled_profiles_use_ground_distance(self):
        points = np.array([[0., 0., 0.], [100., 0., 0.], [200., 0., 0.]])
        mesh = dict(vertices=[[0, -100, 0], [200, -100, 0], [0, 100, 0], [200, 100, 0]],
                    triangles=[[0, 1, 2], [1, 3, 2]])
        track = SimpleNamespace(station=points[:, 0], points=points, width=[4.2] * 3, info={},
                                index=cKDTree(points[:, :2]),
                                road=dict(centre=points, station=points[:, 0], road_right=[[0, 1]] * 3,
                                          driving_mesh=mesh, terrain={'verge': mesh}))
        road = _RoadProfiles(track, 1.15)
        self.assertAlmostEqual(road.maximum_distance, 82.8)
        from habitat import ground_metres
        dist = np.array([42., 82., 95.])
        np.testing.assert_allclose(ground_metres(road, np.full(3, 100.), np.ones(3), dist), dist)


class HabitatTests(unittest.TestCase):
    def test_sparse_band_is_continuous_and_refill_conserves_mixture(self):
        from greece_soft_fill import CLUMP, WIDE_GRASS, STRAW
        from habitat import intensity, STEP, evaluate
        profile = dict(band_bounds={'far': [40., 100.]}, blocks=[
            {'class': 'gentle', 'turn_sign': 1, 'counts': [(WIDE_GRASS, 'right', 'far', 200)]}])
        eligible = {WIDE_GRASS: dict(samples=[('right', 'gentle', 60.)]*5)}
        road = SimpleNamespace(start=0., end=118., heading=lambda _: 0.)
        names, density = intensity(profile, road, eligible, [WIDE_GRASS, STRAW, CLUMP])
        self.assertEqual(set(names), {STRAW, CLUMP})
        a, b = density[1, -1, :, names.index(STRAW)], density[1, -1, :, names.index(CLUMP)]
        np.testing.assert_allclose(a, 2*b)
        self.assertLess(a.max()/a.sum(), .02)
        self.assertGreater(a[int(39/STEP)], 0)
        around = evaluate(density, np.ones(2), np.array([24.999, 25.001]), np.full(2, 60.))
        np.testing.assert_allclose(*around, rtol=.001)
        self.assertFalse(density[0].any())

    def test_rim_crosses_continuously_with_different_woody_tail(self):
        from habitat import transition, TAIL
        xy = np.array([[1., 9.]]*5)
        depth = np.array([-TAIL, -1.e-5, 0., 1.e-5, 40.])
        grass = transition(depth, xy, np.zeros(5, bool), True)
        trees = transition(depth, xy, np.ones(5, bool), True)
        self.assertEqual(grass[0], 0)
        self.assertEqual(grass[-1], 1)
        self.assertLess(trees[2], grass[2])
        self.assertGreater(grass[2], .25)
        self.assertLess(grass[3]-grass[1], 1.e-5)
        for woody in (True, False):
            standard = transition(depth, xy, np.full(5, woody), False)
            np.testing.assert_allclose(standard, [0., 1., 1., 1., 1.])

    def test_desert_extension_reuses_outer_verge_rates(self):
        from habitat import desert_context
        d = np.linspace(16., 32., 257)
        self.assertTrue(np.all((desert_context(d) >= 12.) & (desert_context(d) <= 16.)))
        np.testing.assert_allclose(desert_context([16., 32., 54., 68.]), [16., 16., 54., 68.])

    def test_proposals_repeat_independently_of_tile_order(self):
        from habitat import proposals
        grid = np.array([[0, 0], [8, 2], [-2, 1]])
        road = SimpleNamespace(track=SimpleNamespace(index=cKDTree([[0., 0.]])), scale=1.)
        def points(order):
            values = np.vstack([v for _, v in proposals(road, order, False)])
            return values[values[:, 0].argsort()]
        np.testing.assert_array_equal(points(grid), points(grid[::-1]))

    def test_screen_detects_parallel_rows(self):
        from habitat_audit import screen
        from greece_soft_fill import STRAW
        rows = np.zeros((800, 10))
        rows[:, 0] = rows[:, 6] = np.arange(800)/3.
        rows[:, 1] = rows[:, 7] = 45+10*(np.arange(800)%3)
        rows[:, 9] = 1
        result = screen(rows, [STRAW], 0., 300., 1.)
        self.assertGreater(result['flags'], 0)
        self.assertEqual(result['windows'][0]['top_three'], 1.)
        rows[:, 7] = rows[:, 1] = 10+3*(np.arange(800)%3)
        narrow = screen(rows, [STRAW], 0., 300., 1.25)
        self.assertGreater(narrow['flags'], 0)
        import json
        self.assertTrue(json.loads(json.dumps(narrow))['windows'][0]['narrow'])
        self.assertFalse(result['windows'][0]['narrow'])


if __name__ == '__main__':
    unittest.main()
