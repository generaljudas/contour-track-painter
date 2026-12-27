"""Offline checks for the Munster forest recipe and bank alignment."""
from copy import deepcopy
import struct
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import forest_fill
import munster_forest as forest
from ground_sampling import sample_heights
from project import Ground


def survey():
    s = np.arange(0., 241., 2.)
    points = np.column_stack((s, np.zeros((len(s), 2))))
    # A steep cut to the left of a flat surveyed shoulder and woodland.
    profile = [(-22., 36.), (-2., 0.), (2., 0.), (22., 0.)]
    terrain = dict(vertices=[(x, y, z) for y, z in profile for x in (0., 240.)],
                   triangles=[[i, i+1, i+2] for i in range(6)])
    road = dict(centre=points, station=s, road_right=[[0., 1.]]*len(s),
                driving_mesh=terrain, terrain={'banks': terrain})
    return SimpleNamespace(ground=Ground(road), station=s, points=points,
                           width=np.full(len(s), 4.), info={}, index=cKDTree(points[:, :2]), road=road)


class MunsterForest(TestCase):
    def test_paved_only_reproducible_forest_and_slope_layers(self):
        track = survey()
        library = {p: dict(available=True) for p in forest.ASSETS}
        with patch('project.catalog', return_value=library):
            result = forest_fill.generate(track, pavement=True, manual=[(133., 8.)])
            self.assertEqual(result, forest_fill.generate(track, pavement=True, manual=[(133., 8.)]))
        rows = result['placements']
        self.assertEqual(len(rows), len({p['id'] for p in rows}))
        self.assertTrue(all(p['id'].startswith(forest_fill.MARK) for p in rows))
        self.assertTrue(all(abs(p['y']) >= 2.09 and np.hypot(p['x']-133., p['y']-8.) >= .7 for p in rows))
        self.assertTrue(any('bank-cut' in p['id'] and p['y'] < -3. for p in rows))
        self.assertTrue(any('canopy' in p['id'] and p['y'] > 4. for p in rows))
        self.assertFalse(any('canopy' in p['id'] and p['y'] < -3. for p in rows))
        self.assertFalse(any('Wales' in p['asset'] for p in rows))
        with patch('forest_fill.palette', return_value=forest_fill.TREES+forest_fill.COVER), \
                patch('munster_forest.generate', side_effect=AssertionError):
            gravel = forest_fill.generate(track)
            self.assertEqual(gravel['stats']['recipe'], forest_fill.MARK)
            self.assertFalse(any('-munster-' in p['id'] for p in gravel['placements']))

    def test_litter_and_verge_follow_distinct_bands_and_optional_catalog(self):
        track = survey()

        def plant(paths):
            with patch('project.catalog', return_value={p: dict(available=True) for p in paths}):
                return forest_fill.generate(track, pavement=True)['placements']

        full = plant(forest.ASSETS)
        base = plant(forest.ASSETS[:forest.CURLS])
        self.assertTrue(all(p['asset'] in forest.ASSETS[:forest.CURLS] for p in base))
        for layer in ('canopy', 'scrub'):
            prefix = forest_fill.MARK + layer + '-'
            self.assertEqual([p for p in full if p['id'].startswith(prefix)],
                             [p for p in base if p['id'].startswith(prefix)])

        for index in range(forest.CURLS, len(forest.ASSETS)):
            path = forest.ASSETS[index]
            self.assertIn(path, forest.DETAIL)
            self.assertIn(path, forest.OFFSET)
            self.assertTrue(any(p['asset'] == path for p in full))

        def median_gap(index):
            return np.median([abs(p['y'])-2. for p in full if p['asset'] == forest.ASSETS[index]])

        for index in (forest.LEAVES, forest.CURLS):
            self.assertAlmostEqual(median_gap(index), .22, delta=.07)
        for index in (forest.STONES, forest.CHIPS, forest.GRIT):
            self.assertAlmostEqual(median_gap(index), .43, delta=.08)
        for index in (forest.HERBS, forest.CLOVER):
            self.assertAlmostEqual(median_gap(index), 1.87, delta=.20)
        for p in full:
            if p['asset'] in (forest.ASSETS[forest.FERN_A], forest.ASSETS[forest.FERN_B]):
                self.assertGreaterEqual(abs(p['y'])-2., 2.25)

    def test_short_blades_hold_the_uphill_foot_on_steep_cuts(self):
        track = survey()
        # A 2.8 rise/run face was entirely bare above the old cover limit.
        terrain = track.road['terrain']['banks']
        terrain['vertices'] = [(x, y, 56. if y == -22. else z) for x, y, z in terrain['vertices']]
        track.ground = Ground(track.road)
        with patch('project.catalog', return_value={p: dict(available=True) for p in forest.ASSETS}):
            rows = forest_fill.generate(track, pavement=True)['placements']
        toe = [p for p in rows if 'bank-toe-' in p['id']]
        self.assertGreater(len(toe), 50)
        for p in toe:
            self.assertEqual(p['asset'], forest.ASSETS[forest.GRASS])
            self.assertLess(p['y'], -2.)
            self.assertGreater(-p['y']-2., .57*p['scale']+.05)
        self.assertTrue(any('bank-cut-' in p['id'] and p['y'] < -3. for p in rows))
        cuts = [p for p in rows if 'bank-cut-' in p['id'] and p['y'] < -3.]
        self.assertEqual({p['asset'] for p in cuts},
                         {forest.ASSETS[j] for j in (forest.GRASS, forest.HERBS, forest.CLOVER)})
        self.assertLess(max(p['scale'] for p in cuts if p['asset'] == forest.ASSETS[forest.GRASS]), 1.)

    def test_leaf_patches_reach_steep_faces_within_budget_and_keep_clear(self):
        track = survey()
        self.assertEqual(len(forest._steep_patches(track)[0]), 0)
        terrain = track.road['terrain']['banks']
        terrain['vertices'] = [(x, y, 90. if y == -22. else z) for x, y, z in terrain['vertices']]
        track.ground = Ground(track.road)
        with patch('project.catalog', return_value={p: dict(available=True) for p in forest.ASSETS}):
            def patches():
                rows = forest_fill.generate(track, pavement=True, manual=[(130., -4.)])['placements']
                return [p for p in rows if 'bank-patch-' in p['id']]
            leaves = patches()
            self.assertEqual(leaves, patches())
        self.assertGreater(len(leaves), 10)
        self.assertLessEqual(len(leaves), 1.2*track.station[-1])
        for p in leaves:
            self.assertIn(p['asset'], (forest.ASSETS[forest.CLOVER], forest.ASSETS[forest.HERBS]))
            self.assertTrue(.8 <= -p['y']-2. < 5.8)
            self.assertGreaterEqual(np.hypot(p['x']-130., p['y']+4.), .7)
            self.assertLess(.62*p['scale']+.06, .8)

    def test_rotating_to_the_bank_preserves_random_angles_between_clumps(self):
        track = survey()
        assets = {'grass': dict(path=forest.ASSETS[forest.GRASS])}
        plants = []
        for i, a in enumerate((0., np.pi/4, np.pi/2)):
            c, s = np.cos(a), np.sin(a)
            plants.append(dict(id=forest_fill.MARK+'bank-cut-munster-0-'+str(i),
                               mesh='grass', scale=1., position=[4.+i, -10., 14.4],
                               axes=[[c, s, 0.], [-s, c, 0.], [0., 0., 1.]]))
        forward = np.array([p['axes'][0] for p in plants])
        forest.seat(plants, assets, track)
        frames = np.array([p['axes'] for p in plants])
        np.testing.assert_allclose(frames[:, 0] @ frames[:, 0].T, forward @ forward.T, atol=1.e-10)
        np.testing.assert_allclose(np.linalg.det(frames), np.ones(len(plants)), atol=1.e-10)

    def test_only_long_generated_clumps_shorten_on_steep_faces(self):
        track = survey()
        assets = {k: dict(path=forest.ASSETS[k]) for k in (forest.GRASS, forest.WILLOW, forest.HERBS)}
        def item(kind, x, y, layer):
            return dict(id=forest_fill.MARK+layer+'-munster-0-'+str(x), mesh=kind,
                        scale=1., position=[x, y, 14.4 if y < 0 else 0.], axes=np.eye(3).tolist())

        tall = [item(forest.GRASS, x, -10., 'bank-cut') for x in range(5, 226)]
        willow = item(forest.WILLOW, 60, -10., 'scrub')
        unchanged = [item(forest.GRASS, 4, 10., 'bank'),
                     item(forest.GRASS, 8, -10., 'bank-toe'),
                     item(forest.HERBS, 9, -10., 'bank-cut'),
                     dict(item(forest.GRASS, 10, -10., 'bank'), id='manual')]
        forest.seat(tall+[willow]+unchanged, assets, track)
        sizes = [p['scale'] for p in tall]
        self.assertGreater(np.ptp(sizes), .32)
        self.assertGreaterEqual(min(sizes), .36)
        self.assertLess(max(sizes), .84)
        self.assertLess(willow['scale'], .84)
        self.assertTrue(all(p['scale'] == 1. for p in unchanged))

    def test_apex_litter_follows_inside_of_both_turns_and_resamples_the_lane(self):
        from lidar_scene import build_scene

        x = np.arange(281.)
        y = -10.*np.exp(-((x-80.)/20.)**2)+10.*np.exp(-((x-200.)/20.)**2)
        offsets = np.arange(-8., 9.)
        road, _ = build_scene(dict(center=np.column_stack((x, y, .04*x)), surface='asphalt',
                                   heights=.04*x[:, None]+.08*offsets, offsets=offsets,
                                   widths=np.full_like(x, 5.)), decorate=False)
        track = SimpleNamespace(road=road, station=np.array(road['station']), ground=Ground(road))
        assets = {i: dict(path=forest.ASSETS[i]) for i in
                  (forest.LEAVES, forest.STONES, forest.CHIPS, forest.GRIT, forest.TWIGS)}
        rows = []
        # The first apex turns right and the second turns left. Include
        # both banks, an open straight and a deliberately oversized stone.
        for apex, inside in ((80, 1), (200, -1), (140, 0)):
            for side in (1, -1):
                for k in range(apex-9, apex+10):
                    xy = np.array(road['centre'][k][:2])+side*2.7*np.array(road['road_right'][k])
                    z = track.ground.sample(*xy)[0]
                    for kind in assets:
                        rows.append(dict(id=forest_fill.MARK+'litter-munster-0-'+str(len(rows)),
                                         mesh=kind, station_m=track.station[k], offset_m=side*2.7,
                                         road_clearance_m=.2, axes=np.eye(3).tolist(), scale=.5,
                                         position=[*xy, z], apex=apex, inside=side == inside))
        rows.extend((deepcopy(dict(rows[1], id='manual')),
                     deepcopy(dict(rows[1], id=forest_fill.MARK+'litter-munster-0-large', scale=2.))))
        saved = deepcopy(rows)
        forest.seat(rows, assets, track)
        reverse = deepcopy(saved[::-1])
        forest.seat(reverse, assets, track)
        self.assertEqual(rows, reverse[::-1])
        self.assertEqual(saved[-2], rows[-2])
        self.assertEqual(saved[-1]['position'][:2], rows[-1]['position'][:2])
        # The inside of both bends gets extra leaves. Keep the existing
        # drifts on the outside and on straights byte-for-byte unchanged.
        leaves = [r for r in rows if r['mesh'] == forest.LEAVES]
        baseline = deepcopy([r for r in saved if r['mesh'] == forest.LEAVES])
        with patch.object(forest, '_apex_drift',
                          side_effect=lambda s, lane, along, side, xy: (along, np.zeros_like(along))):
            forest.seat(baseline, assets, track)
        extra = set()
        for before, after in zip(baseline, leaves, strict=True):
            if before != after:
                self.assertTrue(after['inside'])
                extra.add(after['apex'])
        self.assertEqual(extra, {80, 200})
        lane = Ground(dict(road, terrain={'drive': road['driving_mesh']}))
        moved = {80: [], 200: []}
        for before, after in zip(saved, rows, strict=True):
            if before['position'][:2] == after['position'][:2] or after['mesh'] == forest.LEAVES:
                continue
            self.assertTrue(after['inside'])
            self.assertIn(after['mesh'], (forest.STONES, forest.CHIPS, forest.GRIT))
            px, py, z = after['position']
            self.assertAlmostEqual(z, lane.sample(px, py)[0]+forest.OFFSET[assets[after['mesh']]['path']]*.5)
            moved[after['apex']].append(px)
        for apex, points in moved.items():
            self.assertGreater(len(points), 20)
            self.assertLess(np.ptp(points), 10.)
            self.assertAlmostEqual(np.median(points), apex, delta=2.8)

    def test_maple_downhill_cannot_overhang_at_vehicle_height(self):
        kinds = np.full(3, forest.MAPLE)
        chosen = forest.clear_crowns(kinds, np.ones(3), np.array([-4., 1., -3.]), np.array([4., 3., 8.]))
        np.testing.assert_array_equal(chosen, [forest.YOUNG, forest.MAPLE, forest.MAPLE])

    def test_broadleaf_canopy_and_maple_seedlings_have_distinct_roles(self):
        xy = np.indices((90, 90)).reshape(2, -1).T*9.
        density, species, scale = forest.mixture(xy, np.random.default_rng(14))
        self.assertGreater(np.mean(np.isin(species, [forest.MAPLE, forest.BIRCH])), .5)
        self.assertEqual(set(species), {forest.MAPLE, forest.BIRCH, forest.SPRUCE, forest.LARCH, forest.PINE})
        self.assertFalse(set(forest.ASSETS[i] for i in species) & set(forest.DETAIL))
        self.assertIn(forest.ASSETS[forest.SAPLING], forest.DETAIL)
        self.assertTrue(np.all((density > 0.) & (density <= 1.)))
        self.assertGreater(np.ptp(scale), .3)
        np.testing.assert_allclose(forest.slope_weight(np.array([.8, 1.35, 1.85, 2.35, 2.36])),
                                   [1., 1., .625, .25, 0.])

    def test_follow_actual_face_for_both_windings_and_leave_painted_rows_intact(self):
        track = survey()
        xy = np.array([[4., -10.], [225., -19.], [100., 8.], [100., 40.]])
        gradient = np.empty((4, 2))
        grade = np.empty(4)
        z = sample_heights(track.ground, xy, grades=grade, gradients=gradient)
        np.testing.assert_allclose(gradient[:3], [[0., -1.8], [0., -1.8], [0., 0.]])
        np.testing.assert_allclose(grade[:3], [1.8, 1.8, 0.])
        self.assertTrue(np.isnan(gradient[-1]).all() and np.isnan(z[-1]))
        assets = {'grass': dict(path=forest.ASSETS[forest.GRASS]), 'tree': dict(path=forest.ASSETS[forest.MAPLE])}
        grass = dict(id=forest_fill.MARK+'bank-munster-0-0', mesh='grass', scale=1.,
                     axes=np.eye(3).tolist(), position=[*xy[0], z[0]])
        manual = deepcopy(dict(grass, id='hand'))
        tree = deepcopy(dict(grass, mesh='tree', id=forest_fill.MARK+'canopy-munster-0-1'))
        before = deepcopy(manual)
        forest.seat([grass, manual, tree], assets, track)
        self.assertEqual(before, manual)
        self.assertEqual(tree['axes'], np.eye(3).tolist())
        self.assertLess(tree['position'][2], z[0])
        axes = np.array(grass['axes'])
        np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1.e-10)
        np.testing.assert_allclose(axes[2], np.array([0., 1.8, 1.])/np.hypot(1., 1.8))
        self.assertAlmostEqual(np.linalg.det(axes), 1.)

    def test_known_grass_lod_prefix_and_unknown_variation(self):
        from assets import material_slots
        from stagegen.build import writers as w

        path = forest.ASSETS[forest.GRASS]
        for value in (1, 2):
            data = (w._hdr_for([1, 3, 4, 26]) + struct.pack('<III', value, 1, 1)
                    + w._hdr_for([0, 1, 2, 3, 4], [4]) + struct.pack('<i4I', -1, 0, 0, 0, 0))
            with patch('assets.mesh', return_value=(None, data)), patch('assets.import_path', return_value='grass'):
                if value == 1:
                    self.assertEqual(material_slots(path), ('grass',))
                else:
                    with self.assertRaisesRegex(ValueError, 'grass layout'):
                        material_slots(path)
