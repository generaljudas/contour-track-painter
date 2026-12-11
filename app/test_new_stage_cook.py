"""Regression checks for imported-stage build safety, without game writes."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import project
import new_stage_cook as cooker


class ImportedCookTests(unittest.TestCase):
    def test_worker_count_scales_with_cpu_memory_and_draft_size(self):
        import placement_workers as workers
        gib = 1024**3
        for count, ram, placements, expected in (
            (2, 16*gib, 528_150, 1),
            (4, 16*gib, 528_150, 2),
            (12, 16*gib, 528_150, 4),
            (12, 3*gib, 528_150, 2),
            (12, 0, 528_150, 1),
            (12, 16*gib, 112, 1),
        ):
            with self.subTest(cpu=count, ram=ram, placements=placements):
                with patch.object(workers.os, 'cpu_count', return_value=count), \
                     patch.object(workers, 'available_memory', return_value=ram):
                    self.assertEqual(workers.worker_count(placements), expected)

    def track(self, folder=None):
        return SimpleNamespace(level='ContourLidar0123456789ab', key='lidar-0123456789ab',
                               road={'surface':'fine_gravel', 'station':[0, 98.288]},
                               instances={}, metadata={'test_window':{'from_m':40.,'to_m':58.288}},
                               folder=folder)

    def test_alpha_rejects_unvalidated_rendering_before_building_ground(self):
        cases = [({'far_away':{'preset':'mountains'}}, 'far-away'),
                 ({'removed':['stock-object']}, 'original scenery'),
                 ({'road_texture_width_m':float('nan')}, 'texture extension')]
        for doc, message in cases:
            with self.subTest(doc=doc), self.assertRaisesRegex(ValueError, message):
                cooker._inputs(doc, self.track())

    def test_360_background_is_an_explicit_supported_lidar_choice(self):
        self.assertIsNotNone(cooker._inputs({'far_away':{'preset':'wales_360'}}, self.track()))
        with self.assertRaisesRegex(ValueError, '360'):
            cooker._inputs({'far_away':{'preset':'elatia_a', 'side':'right',
                'distance_m':600, 'scale':.25, 'station_fraction':.5, 'height_offset_m':0}}, self.track())

    def test_short_window_never_shortens_native_gameplay_corridor(self):
        track = self.track()
        window = cooker._inputs({'added':[{'asset':cooker.LOW_BOXTHORN}]}, track)
        self.assertAlmostEqual(window['length_m'], 18.288)
        self.assertEqual(track.road['station'][-1], 98.288)
        self.assertEqual(window['from_m'], 40)
        with self.assertRaisesRegex(ValueError, 'within the measured route'):
            cooker._inputs({'test_window':{'from_m':40.,'to_m':110.}}, track)
        track.road['station'][-1] = 18.288
        with self.assertRaisesRegex(ValueError, '80 measured metres'):
            cooker._inputs({}, track)

    def test_failed_ground_build_restores_shared_writer_palette(self):
        import lidar_native
        original = lidar_native.MATERIALS
        with tempfile.TemporaryDirectory(prefix='contour-cook-test-') as temp:
            track = self.track(Path(temp)/'project')
            fs = SimpleNamespace(build='fixture', paks=Path(temp)/'game'/'Paks')
            with patch.object(lidar_native, 'build_world', side_effect=ValueError('fixture failure')):
                with self.assertRaisesRegex(ValueError, 'fixture failure'):
                    cooker._base_world(track, fs, lambda _:None)
            self.assertIs(lidar_native.MATERIALS, original)
            self.assertFalse(any((track.folder/'native-cache').glob('*/contour-ground.json')))

    def test_cook_and_cache_cannot_target_game_content(self):
        with tempfile.TemporaryDirectory(prefix='contour-cook-test-') as temp:
            fs = SimpleNamespace(paks=Path(temp)/'game'/'Paks')
            with self.assertRaisesRegex(ValueError, 'outside the game'):
                cooker._safe_directory(fs.paks/'~mods'/'build', fs)
            track = self.track(fs.paks/'~mods'/'project')
            with self.assertRaisesRegex(ValueError, 'outside the game'):
                cooker._base_world(track, SimpleNamespace(build='fixture', paks=fs.paks), lambda _:None)


if __name__ == '__main__':
    unittest.main()
