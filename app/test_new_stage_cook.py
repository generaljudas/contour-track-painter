"""Regression checks for imported-stage build safety, without game writes."""
import tempfile
import unittest
import pickle
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import project
import new_stage_cook as cooker


class ImportedCookTests(unittest.TestCase):
    def test_flying_finish_reserves_braking_space_and_invalidates_old_timing(self):
        route = self.track()
        route.road['station'] = [0., 4064.]
        road, _ = cooker.world_road(route)
        self.assertEqual(road['authored_runout_m'], 350.)
        self.assertNotIn('authored_runout_m', route.road)
        self.assertEqual(cooker.standard_runout({'station':[0., 3200.]}, None), 160.)
        self.assertIsNone(cooker.standard_runout({'station':[0., 3000.]}, None))
        self.assertIsNone(cooker.standard_runout(road, None))
        self.assertIsNone(cooker.standard_runout(route.road, {'practice':True}))
        self.assertIsNone(cooker.standard_runout(dict(route.road, event_timing_start_m=310), None))
        report = dict(sector_stations_m=[40, 1264, 2488, 3714], surveyed_finish_runout_m=350.)
        self.assertTrue(cooker.finish_matches(report, 4064., 350.))
        self.assertFalse(cooker.finish_matches(dict(report, surveyed_finish_runout_m=120.), 4064., 350.))
        self.assertFalse(cooker.finish_matches(dict(report, sector_stations_m=[40, 1341, 2642, 3944]), 4064., 350.))

    def test_structures_use_static_components_and_vegetation_stays_grouped(self):
        house = '/Game/Props/GreeceBuildings/Shed/SM_Shed'
        grass = '/Game/Foliage/GroundCover/Grass/SM_Grass'
        fit = dict(rotation=[[1, 0, 0], [0, 1, 0], [0, 0, 1]], origin_ue_m=[0, 0, 0])
        plants = [dict(id=pid, mesh=mesh, position=[i, 2, 0])
                  for i, (pid, mesh) in enumerate([('shed-a', house), ('grass-a', grass),
                                                  ('shed-b', house), ('grass-b', grass)])]
        route = self.track()
        assets = {mesh: {'path': mesh} for mesh in (house, grass)}
        structures = [(b'shed-a', {'copy_id': 'shed-a'}), (b'shed-b', {'copy_id': 'shed-b'})]
        with patch('native_foliage.encode', return_value=(b'grass', {'copy_id': 'grass'})) as instanced, \
             patch('native_foliage.encode_structure', side_effect=structures) as static:
            records, cells = cooker.encode_cells(plants, assets, fit, route, False, lambda _: None, index_start=7)
        self.assertEqual([record['placement_ids'] for record in records],
                         [['grass-a', 'grass-b'], ['shed-a'], ['shed-b']])
        self.assertEqual([data for _, data in cells], [b'grass', b'shed-a', b'shed-b'])
        instanced.assert_called_once_with([plants[1], plants[3]], fit, route.level, 7, mesh_path=grass, greece=False, dense=False)
        self.assertEqual([call.args for call in static.call_args_list],
                         [(plants[0], fit, route.level, 8, house), (plants[2], fit, route.level, 9, house)])

    def test_scene_reports_exact_blocked_placement_and_can_omit_it_from_a_cook(self):
        route = self.track()
        route.anchor = lambda x, y: (310., y, -1., (10.,)) if y == 0 else (310., y, 1., (10.,))
        route.scenery = {'assets': {}}
        asset = '/Game/Props/Fixture'
        allowed = dict(id='kept', asset=asset, x=12., y=4., angle=0., scale=1., radius=1.)
        blocked = dict(allowed, id='blocked', y=0.)
        doc = dict(stage=route.key, added=[blocked, allowed], removed=[])
        with patch.object(project,'validate',return_value=route), patch.object(
                project,'catalog',return_value={asset:{'group':'Props','name':'Fixture','source':'Fixture'}}):
            with self.assertRaisesRegex(project.PlacementError, 'driving lane at 0.31 km') as fail:
                project.scene_export(doc)
            issue = pickle.loads(pickle.dumps(fail.exception)).issue
            self.assertEqual(issue, dict(id='blocked', asset_name='Fixture', x=12., y=0.,
                                         station_m=310., reason='road', can_omit=True))
            scene = project.scene_export(doc, omit_unplaceable=True)
            self.assertEqual(scene['omitted_placement_ids'], ['blocked'])
            self.assertEqual([item['id'] for item in scene['instances']], ['kept'])
            self.assertEqual(doc['added'], [blocked, allowed])
            blocked['id'] = 'event-start-gantry'
            with self.assertRaises(project.PlacementError) as gate:
                project.scene_export(doc, omit_unplaceable=True)
            self.assertFalse(gate.exception.issue['can_omit'])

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

    def test_guide_stands_on_the_bank_and_both_child_events_follow_the_approach(self):
        import numpy as np
        from lidar_startup import guide_ground, guide_events
        from procmesh import ORIGIN
        from native import pose
        from test_replay_cameras import route
        t = route(130, grade=.06, bank=.04)
        location = (ORIGIN + [42., -3.3, 9.]) * 100
        self.assertAlmostEqual(guide_ground(t.road, location), ORIGIN[2] + t.ground.sample(42., -3.3)[0])
        for long, start, spawn in [(False, 16., 7.), (True, 40., 5.), (True, 60., 25.)]:
            road = dict(t.road, contour_long_start=long, event_timing_start_m=start)
            events = guide_events(road, location, 90.)
            self.assertEqual(events['Start']['station_m'], spawn)
            self.assertTrue(spawn < events['ComeCloser']['station_m'] < start - 1.)
            for event in events.values():
                x, y, z = event['relative_cm']
                np.testing.assert_allclose(location + [-y, x, z], pose(road, event['station_m'])[0])

    def test_start_approach_needs_physical_road_through_both_start_positions(self):
        import numpy as np
        from lidar_native import verify_start_approach
        from lidar_scene import build_scene

        stations = np.arange(0., 81., 2.)
        points = np.column_stack((stations, stations * 0, stations * .05))
        road, _ = build_scene(dict(id='fixture', center=points, surface='gravel', width_m=4.,
                                   heights=np.broadcast_to(points[:, 2:3], (len(points), 3)),
                                   offsets=[-4., 0., 4.]), decorate=False)
        contact = verify_start_approach(road)
        self.assertEqual(contact['timing_line_station_m'], 40.)
        self.assertEqual(contact['quick_start_trigger_station_m'], 39.)
        self.assertEqual(contact['drive_to_line_m'], 35.)
        self.assertEqual(contact['surveyed_road_behind_spawn_m'], 5.)
        self.assertGreaterEqual(contact['wheel_contact_samples'], 144)

        custom = verify_start_approach({**road, 'event_timing_start_m': 50.})
        self.assertEqual(custom['timing_line_station_m'], 50.)
        self.assertEqual(custom['quick_start_trigger_station_m'], 49.)
        self.assertEqual(custom['spawn_station_m'], 15.)

        columns = road['driving_columns']
        mesh = road['driving_mesh']
        mesh['triangles'] = [face for face in mesh['triangles'] if max(face) < 9 * columns
                             or min(face) >= 11 * columns]
        with self.assertRaisesRegex(ValueError, 'start approach loses road contact'):
            verify_start_approach(road)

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
