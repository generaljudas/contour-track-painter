"""Isolated trial writer checks. No game, survey downloads or workspace edits."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import project
import new_stage_cook
from foliage_trial import FoliageTrial, render_profile, spatial_sort, trial_batches


class TrialTests(unittest.TestCase):
    def test_control_and_trial_keep_placements_and_leave_props_alone(self):
        grass = '/Game/Foliage/GroundCover/Grass/SM_Grass'
        prop = '/Game/Props/Rock/SM_Rock'
        track = SimpleNamespace(key='lidar-123456789abc', level='ContourLidar123456789abc')
        assets = {mesh: dict(path=mesh) for mesh in (grass, prop)}
        plants = [dict(mesh=mesh, id=mesh+str(i), position=[x+i/100, (i*7)%40, 0])
                  for mesh, x, n in [(grass, 0, 224), (grass, 105, 10), (prop, 0, 65)]
                  for i in range(int(x), int(x)+n)]
        fit = dict(rotation=[[1, 0, 0], [0, 1, 0], [0, 0, 1]], origin_ue_m=[0, 0, 0])
        for optimized, count in [(False, 5), (True, 2)]:
            stats = FoliageTrial([dict(id='a')], 220, optimized).start()

            def encode(batch, fit, level, number, *, mesh_path, greece, dense):
                self.assertEqual(dense, optimized and mesh_path == grass)
                self.assertLessEqual(len(batch), 224 if dense else 56)
                for axis in (0, 1):
                    span = [row['position'][axis] for row in batch]
                    self.assertLessEqual(max(span)-min(span), 50)
                return b'', dict(copy_id=str(number))

            with patch('native_foliage.encode', side_effect=encode), patch('showcases.identify', return_value=None):
                records, _ = new_stage_cook.encode_cells(plants, assets, fit, track, True, lambda _: None,
                                                          trial_stats=stats)
            self.assertCountEqual([p for r in records for p in r['placement_ids']], [r['id'] for r in plants])
            self.assertEqual(stats['instances'], 234)
            self.assertEqual(stats['standard_groups'], 5)
            self.assertEqual(stats['emitted_groups'], count)
            self.assertEqual(len(records), count+2)

    def test_maximum_groups_do_not_change_coverage_or_expand_tiles(self):
        mesh = '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03'
        grass = '/Game/Foliage/GroundCover/Greece/SM_FieldGrass_02'
        prop = '/Game/Props/Other/SM_Shed'
        fit = dict(rotation=[[1,0,0],[0,1,0],[0,0,1]], origin_ue_m=[0,0,0])
        stats = FoliageTrial([dict(id='test')], 256, maximum=True).start()
        plants = [dict(position=[i%24, i//24, 0], id=str(i)) for i in range(449)]
        tile = {(mesh, 0, 0): plants, (grass, 0, 0): plants[:33], (prop, 0, 0): plants[:57]}
        groups = trial_batches(tile, fit, stats)
        self.assertEqual(stats['standard_groups'], 10)
        self.assertEqual(stats['emitted_groups'], 3)
        self.assertEqual(stats['instances'], 482)
        self.assertEqual([len(g) for m,g in groups if m==mesh], [448,1])
        self.assertEqual([len(g) for m,g in groups if m==prop], [56,1])
        self.assertCountEqual([p['id'] for m,g in groups if m==mesh for p in g],
                              [p['id'] for p in plants])
        by_position = sorted(plants, key=lambda p: (*p['position'][:2], p['id']))
        self.assertEqual([g for m,g in groups if m==mesh][0], spatial_sort(by_position[:448]))
        self.assertLess(render_profile(grass)[1], render_profile(mesh)[0])
        self.assertLess(render_profile(grass+'Debri')[1], render_profile(grass)[1])
        self.assertEqual(stats['max_render']['shrub'], render_profile(mesh))
        with self.assertRaises(ValueError):
            render_profile(prop)
        with self.assertRaises(ValueError):
            FoliageTrial([{}], 256, optimized=False, maximum=True).start()

    def test_maximum_sorts_long_subtrees_before_splitting(self):
        plants = [dict(position=[x, y, 0]) for x in range(8) for y in range(14)]
        result = spatial_sort(plants)
        self.assertEqual(len(result), 112)
        self.assertEqual(max(p['position'][1] for p in result[:56]), 6)
        self.assertEqual(min(p['position'][1] for p in result[56:]), 7)

    def test_layout_is_part_of_recipe(self):
        a = FoliageTrial([dict(id='a', x=1.)], 200).start()
        b = FoliageTrial([dict(id='a', x=2.)], 200).start()
        self.assertNotEqual(a['edge_sha256'], b['edge_sha256'])
        for rows, width in [([], 100), ([{}], 257), ([{}], float('nan'))]:
            with self.assertRaises(ValueError):
                FoliageTrial(rows, width).start()
