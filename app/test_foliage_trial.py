"""Isolated trial writer checks. No game, survey downloads or workspace edits."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import project
import new_stage_cook
from foliage_trial import FoliageTrial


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

    def test_layout_is_part_of_recipe(self):
        a = FoliageTrial([dict(id='a', x=1.)], 200).start()
        b = FoliageTrial([dict(id='a', x=2.)], 200).start()
        self.assertNotEqual(a['edge_sha256'], b['edge_sha256'])
        for rows, width in [([], 100), ([{}], 257), ([{}], float('nan'))]:
            with self.assertRaises(ValueError):
                FoliageTrial(rows, width).start()
