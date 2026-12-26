"""Synthetic forest checks with no game installation or downloaded assets."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import forest_fill as forest
from dune_surround import prepare_terrain
from far_away import validate_config
from horizon import FOREST_PRESET
from project import Ground


class ForestTests(TestCase):
    def test_cliff_manual_gate_and_repeatability(self):
        points = np.zeros((101, 3))
        points[:, 0] = np.arange(101)*2.
        mesh = dict(vertices=[[x, y, max(0., -2*y)] for y in (-16., 0., 16.) for x in (0., 200.)],
                    triangles=[[0, 1, 2], [1, 3, 2], [2, 3, 4], [3, 5, 4]])
        road = dict(centre=points, station=points[:, 0], road_right=[[0, 1]]*101,
                    driving_mesh=mesh, terrain={'verge': mesh}, authored_runout_m=66.)
        track = SimpleNamespace(ground=Ground(road), station=points[:, 0], points=points,
                                width=np.full(101, 4.2), info={}, index=cKDTree(points[:, :2]), road=road)
        with patch('forest_fill.palette', return_value=forest.TREES+forest.COVER):
            a = forest.generate(track, manual=[(82., 4.)])
            self.assertEqual(a, forest.generate(track, manual=[(82., 4.)]))
            outer = forest.outer_rows(track)
            self.assertEqual(outer, forest.outer_rows(track))
            self.assertEqual(len(outer), len({p['id'] for p in outer}))
            for layer, reach in [('grass', 35.), ('willow', 62.)]:
                xy = [(p['x'], p['y']) for p in outer if p['id'].startswith('forest-edge-'+layer+'-')]
                self.assertGreater(len(xy), 10)
                distance = track.index.query(xy)[0]
                self.assertGreater(distance.max(), 16.)
                self.assertLessEqual(distance.max(), reach)
        self.assertGreater(a['stats']['rejected_cliff'], 50)
        rows = a['placements']
        self.assertGreater(len(rows), 500)
        self.assertTrue(any(p['id'].startswith(forest.MARK+'bank') and p['y'] > 8 for p in rows))
        self.assertTrue(all(p['id'].startswith(forest.MARK) for p in rows))
        self.assertEqual(len({p['id'] for p in rows}), len(rows))
        for p in rows:
            self.assertGreaterEqual(p['y'], 2.17)
            self.assertGreaterEqual(np.hypot(p['x']-82., p['y']-4.), .65)
            if abs(p['x']-134) < 14 and p['asset'] in forest.TREES:
                self.assertGreater(p['y'], 7.1)

    def test_clearings_and_closed_stands_share_one_continuous_field(self):
        xy = np.indices((100, 100)).reshape(2, -1).T*11.
        density, _ = forest.woodland(xy)
        self.assertGreater(np.mean(density < .1), .05)
        self.assertGreater(np.mean(density > .9), .35)
        for outer in (False, True):
            same, indexes, sizes = forest.trees(xy, np.random.default_rng(7), outer=outer)
            np.testing.assert_array_equal(same, density)
            self.assertTrue(np.all((indexes >= 0) & (indexes < len(forest.TREES))))
            self.assertTrue(np.all(sizes > 0))

    def test_writer_rejects_pending_legacy_forest_but_keeps_other_roads(self):
        from new_stage_cook import writers
        from workflow import requires_rebuild
        job = dict(stage='lidar-123456789abc', plan=dict(stage_version=dict(surround='forest_360')),
                   writers=writers())
        with patch('stage_protection.policies', return_value={}), patch('workflow._showcase', return_value=None):
            self.assertTrue(requires_rebuild(job))
            job['writers'] = writers(forest=True)
            self.assertFalse(requires_rebuild(job))
            self.assertEqual(job['writers']['gravel_surface'], 'hafren-gravel-v3')
            self.assertNotIn('forest', writers())

    def test_older_ground_needs_new_forest_gravel(self):
        from incremental_paint import _has_continuous_dunes
        from continuous_ground import STYLE
        from ground_masks import FOREST_ROAD, FOREST_TRIM, FOREST_SOIL
        from new_stage_cook import PALETTE
        self.assertNotEqual(FOREST_ROAD, PALETTE['road'])
        for asset in (FOREST_ROAD, FOREST_TRIM, FOREST_SOIL):
            self.assertIn('WalesS4HafrenSouth', asset)
        audit = dict(ground_style=dict(style=STYLE, material='soil'),
                     horizon=dict(preset=FOREST_PRESET, forest_version=3, material='soil',
                                  forest_instances=350, open_survey_edges=0))
        self.assertFalse(_has_continuous_dunes(audit))
        audit['ground_style']['surface_trial'] = dict(profile='hafren-gravel-v1')
        self.assertFalse(_has_continuous_dunes(audit))
        audit['horizon']['forest_version'] = 4
        self.assertFalse(_has_continuous_dunes(audit))
        audit['ground_style']['surface_trial'] = dict(profile='hafren-gravel-v2')
        self.assertFalse(_has_continuous_dunes(audit))
        audit['ground_style']['surface_trial']['profile'] = 'hafren-gravel-v3'
        self.assertFalse(_has_continuous_dunes(audit))
        audit['horizon']['forest_version'] = 5
        self.assertTrue(_has_continuous_dunes(audit))
        audit['horizon']['open_survey_edges'] = 1
        self.assertFalse(_has_continuous_dunes(audit))

    def test_native_grass_material_is_confined_to_forests(self):
        from native_foliage import FOREST_GRASS, FOREST_MATERIAL, GRASS_MATERIALS, overrides
        from driver_preview import section_material
        stock, bright = GRASS_MATERIALS[FOREST_GRASS]
        self.assertNotIn(FOREST_MATERIAL, (stock, bright))
        self.assertEqual(section_material(FOREST_GRASS, stock, True, True), FOREST_MATERIAL)
        self.assertEqual(section_material(FOREST_GRASS, stock, True), bright)
        self.assertEqual(overrides(True, True)[FOREST_GRASS], (stock, FOREST_MATERIAL))
        self.assertEqual(overrides(True, False)[FOREST_GRASS], (stock, bright))
        for path, pair in GRASS_MATERIALS.items():
            if path != FOREST_GRASS:
                self.assertEqual(overrides(True, True)[path], pair)

    def test_forest_ground_has_its_own_paired_masks(self):
        from ground_masks import control_maps, _pages, PAGE_BYTES, MIPS
        welsh, legacy = control_maps(forest=True), control_maps()
        first, second = (np.asarray(welsh[k]) for k in ('M1', 'M2'))
        np.testing.assert_array_equal(first[..., 3], second[..., 0])
        self.assertGreater(np.mean(first[..., 3]), 200)
        self.assertGreater(np.std(first[..., 3]), 10)
        self.assertTrue((np.asarray(legacy['M1'])[..., 3] == 0).all())
        for name in ('M1', 'M2'):
            self.assertEqual(len(_pages(welsh[name], False)), 4+MIPS*PAGE_BYTES)

    def test_join_and_no_survey_overlap(self):
        validate_config(dict(preset=FOREST_PRESET))
        points = np.array([[0., 0., 0.], [100., 0., 2.]])
        mesh = dict(vertices=[[0,-10,0],[100,-10,2],[100,10,2],[0,10,0]],
                    triangles=[[0,1,2],[0,2,3]])
        route = SimpleNamespace(points=points, road=dict(centre=points, driving_mesh=mesh, terrain={}))
        v, f, normal, report = prepare_terrain(route, forest=True)(0)
        self.assertEqual(report['open_survey_edges'], 0)
        self.assertEqual(report['coverage_degrees'], 360)
        self.assertFalse(report['collision'])
        self.assertGreater(report['relief_m'], 100)
        np.testing.assert_allclose(np.linalg.norm(normal, axis=1), 1.)
        x, y = v[f, :2].mean(axis=1).T
        self.assertFalse(np.any((x > 0) & (x < 100) & (abs(y) < 10)))
