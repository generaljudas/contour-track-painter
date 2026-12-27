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
