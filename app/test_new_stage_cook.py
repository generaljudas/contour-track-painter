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
    def test_extended_visibility_is_opt_in_for_gravel_and_only_pins_welsh_trees(self):
        import forest_canopy
        import numpy as np
        route = self.track()
        fit = dict(rotation=np.eye(3), origin_ue_m=np.zeros(3))
        meshes = list(forest_canopy.SLOTS) + ['/Game/Foliage/Trees/SM_Other', '/Game/SM_WildGrass01']
        assets = {m: dict(path=m) for m in meshes}
        plants = [dict(id=str(i), mesh=m, position=[10., 0., 0.]) for i, m in enumerate(meshes)]
        for option, surface, forest, expected in (
                (None, 'fine_gravel', True, False), ('extended', 'fine_gravel', True, True),
                ('extended', 'asphalt', True, False), ('extended', 'fine_gravel', False, False)):
            route.metadata['forest_visibility'] = option
            route.road['surface'] = surface
            for exterior in (False, True):
                with patch('new_stage_cook.distant_trees', return_value=set()), patch(
                        'native_foliage.encode', side_effect=lambda *a, **kw: (b'', {'copy_id': str(a[3])})) as enc:
                    records, _ = cooker.encode_cells(plants, assets, fit, route, False, lambda _: None,
                                                     forest=forest, exterior=exterior)
                self.assertCountEqual([r['mesh'] for r in records], meshes)
                self.assertTrue(all(c.kwargs.get('extended', False) == expected for c in enc.call_args_list))
                pins = {r['mesh'] for r in records if r.get('stream_with_route')}
                self.assertEqual(pins, set(forest_canopy.SLOTS) - {forest_canopy.WILLOW} if expected else set())

    def test_bank_stones_only_use_the_gravel_detail_policy(self):
        from forest_banks import STONE
        from native_foliage import forest_detail
        self.assertEqual(forest_detail(STONE), (.85, 32, 60))
        self.assertEqual(forest_detail(STONE, extended=True), (1., 80, 120))
        self.assertIsNone(forest_detail(STONE, pavement=True))
        self.assertIsNone(forest_detail(STONE, pavement=True, extended=True))

    def test_extended_ground_detail_and_reuse(self):
        from native_foliage import forest_detail
        import workflow
        for mesh, original, extended in (
                ('WildGrass01', (42, 76), (100, 170)), ('Ribwort_01', (42, 76), (100, 170)),
                ('Drygrass09', (60, 95), (120, 195)), ('DeadBranchesqjuwd01', (25, 52), (75, 125)),
                ('Stones_and_Pebbles_Pack_001', (22, 40), (70, 105))):
            self.assertEqual(forest_detail('SM_'+mesh), (.85, *original))
            self.assertEqual(forest_detail('SM_'+mesh, extended=True), (1., *extended))
        self.assertIsNone(forest_detail('SM_SpruceWales02', extended=True))
        self.assertEqual(cooker.writers(), cooker.writers(extended=True))
        self.assertEqual(cooker.writers(forest=True, pavement=True),
                         cooker.writers(forest=True, pavement=True, extended=True))
        self.assertNotEqual(cooker.writers(forest=True), cooker.writers(forest=True, extended=True))
        for extra in ({}, {'camber': {}}, {'base_content': 'saved'}):
            for extended in (False, True):
                signature = cooker.writers(forest=True, extended=extended)
                version = dict(surround='forest_360', writers=signature.copy())
                job = dict(stage=self.track().key, writers=signature, plan=dict(stage_version=version), **extra)
                self.assertFalse(workflow.requires_rebuild(job))
                version['writers'] = cooker.writers(forest=True, extended=not extended)
                self.assertTrue(workflow.requires_rebuild(job))
                version['writers'] = signature
                signature['forest_visibility'] = 0
                self.assertTrue(workflow.requires_rebuild(job))

    def test_forest_keeps_tree_shadows_at_each_switchback_and_separates_far_stems(self):
        import numpy as np
        from scipy.spatial import cKDTree
        route = self.track()
        # Two parallel legs and a connecting hairpin, sampled every 10 m.
        route.points = np.array([(x, 0, 0) for x in range(0, 401, 10)] +
                                [(400, y, 0) for y in range(10, 150, 10)] +
                                [(x, 150, 0) for x in range(400, -1, -10)])
        route.index = cKDTree(route.points[:, :2])
        route.width = np.full(len(route.points), 4.)
        route.width[-1] = 8.
        assets = {'tree': {'path': '/Game/Foliage/Trees/SM_Spruce'},
                  'cover': {'path': '/Game/Foliage/GroundCover/SM_Willow'}}
        # 65 m clearance + 4 m maximum half-width + 5 m half-step = 74 m.
        # The first two share a tile. Height must never exclude the return leg.
        plants = [dict(id='first', mesh='tree', position=[0, 74, 0]),
                  dict(id='far', mesh='tree', position=[0, 74.1, 0]),
                  dict(id='return', mesh='tree', position=[0, 76, 200]),
                  dict(id='turn', mesh='tree', position=[399, 75, -90]),
                  dict(id='willow', mesh='cover', position=[0, 75, 0])]
        self.assertEqual(cooker.distant_trees(plants, assets, route), {'far'})
        fit = dict(rotation=np.eye(3), origin_ue_m=np.zeros(3))
        for forest in (False, True):
            with patch('native_foliage.encode', side_effect=lambda *a, **kw: (b'', {'copy_id': str(a[3])})) as enc:
                records, _ = cooker.encode_cells(plants, assets, fit, route, False, lambda _: None,
                                                 forest=forest, exterior=forest)
            for record, call in zip(records, enc.call_args_list, strict=True):
                far = forest and 'far' in record['placement_ids']
                self.assertEqual(call.kwargs['distant'], far)
                self.assertEqual(record.get('distant_tree', False), far)
                if far:
                    self.assertEqual(record['placement_ids'], ['far'])
            self.assertCountEqual([pid for r in records for pid in r['placement_ids']], [p['id'] for p in plants])

    def test_shadow_range_changes_only_on_exterior_paved_woodland(self):
        import numpy as np
        from scipy.spatial import cKDTree
        route = self.track()
        route.points = np.array([(0, 0, 0), (2, 0, 0), (4, 0, 0)])
        route.index = cKDTree(route.points[:, :2])
        route.width = np.full(3, 4.)
        assets = {'tree': {'path': '/Game/Foliage/Trees/SM_Maple'}}
        # Retain the 2 m half width plus a 1 m sampling allowance on both sides.
        plants = [dict(id=name, mesh='tree', position=[2., y, 120.]) for name, y in
                  [('near', 35.), ('middle', -35.1), ('far', 68.1)]]
        fit = dict(rotation=np.eye(3), origin_ue_m=np.zeros(3))
        for paved in (False, True):
            route.road['surface'] = 'asphalt' if paved else 'fine_gravel'
            for exterior in (False, True):
                with self.subTest(paved=paved, exterior=exterior), patch(
                        'native_foliage.encode', side_effect=lambda *a, **kw: (b'', {'copy_id': str(a[3])})) as enc:
                    records, _ = cooker.encode_cells(plants, assets, fit, route, False, lambda _: None,
                                                     forest=True, exterior=exterior)
                    expected = {'middle', 'far'} if paved and exterior else {'far'}
                    self.assertCountEqual([p for r in records for p in r['placement_ids']], ['near', 'middle', 'far'])
                    for r, call in zip(records, enc.call_args_list, strict=True):
                        for pid in r['placement_ids']:
                            self.assertEqual(call.kwargs['distant'], pid in expected)
                            self.assertEqual(r.get('distant_tree', False), pid in expected)

    @patch('ground_sampling.sample_heights', side_effect=lambda terrain, xy: xy[:, 0]*0.)
    def test_elatia_shadows_do_not_shorten_streaming_or_change_the_outer_tree_list(self, heights):
        import numpy as np
        from scipy.spatial import cKDTree
        from desert_stands import SHRUBS
        from dune_fade import MOUNTAIN_MARK
        route = self.track()
        route.station, route.ground = np.array([0., 2.]), None
        route.points = np.array([[0., 0., 0.], [2., 0., 0.]])
        route.width = np.full(2, 5.)
        route.index = cKDTree(route.points[:, :2])
        fit = dict(rotation=np.eye(3), origin_ue_m=np.zeros(3))
        plants = [dict(id=MOUNTAIN_MARK+name, mesh=0, scale=scale, position=[0., d, 0.])
                  for name, d, scale in [('near', 35., .1), ('mid', 119., .96),
                                         ('small', 119., .45), ('far', 340., 2.)]]
        for enabled in (False, True):
            with patch('native_foliage.encode', side_effect=lambda *a, **kw: (b'', {'copy_id': str(a[3])})) as enc:
                records, _ = cooker.encode_cells(plants, [dict(path=SHRUBS[0])], fit, route, True,
                                                  lambda _: None, exterior=True, hillside=enabled)
            all_ids = [p for r in records for p in r['placement_ids']]
            self.assertCountEqual(all_ids, [p['id'] for p in plants])
            for rec, call in zip(records, enc.call_args_list, strict=True):
                for p in rec['placement_ids']:
                    mid = enabled and p == MOUNTAIN_MARK+'mid'
                    streamed = p != MOUNTAIN_MARK+'near'
                    self.assertEqual(rec.get('hillside_shadow', False), mid)
                    self.assertEqual(rec.get('stream_with_route', False), streamed)
                    self.assertEqual(rec.get('distant_tree', False), streamed and not mid)
                    self.assertEqual(call.kwargs['distant'], streamed and not mid)

    def test_forest_grouping_respects_footprint_and_mesh(self):
        fit = dict(rotation=[[1,0,0],[0,1,0],[0,0,1]], origin_ue_m=[-150,0,0])
        assets = {'tree': {'path': '/Game/Foliage/Trees/SM_Tree'},
                  'cover': {'path': '/Game/Foliage/GroundCover/SM_Grass'}}
        route = self.track()

        def pack(extent, *, forest=True, exterior=False, enabled=1):
            plants = [dict(id=str(i), mesh=k, position=[x,1,0]) for i,(x,k) in enumerate(
                [(1,'tree'), (extent,'tree'), (extent,'cover')])]
            with patch('new_stage_cook.distant_trees', return_value=set()), patch(
                    'native_cook.FOREST_PACKING', enabled), patch(
                    'native_foliage.encode', side_effect=lambda *a, **kw: (b'', {'copy_id': str(a[3])})):
                records, _ = cooker.encode_cells(plants, assets, fit, route, False, lambda _: None,
                                                 forest=forest, exterior=exterior)
            return {r['mesh']: r['placement_ids'] for r in records}, len(records)

        for exterior, width in [(False,100), (True,150)]:
            grouped, n = pack(width-1, exterior=exterior)
            self.assertEqual(n, 2)
            self.assertEqual(grouped[assets['tree']['path']], ['0','1'])
            self.assertEqual(grouped[assets['cover']['path']], ['2'])
            self.assertEqual(pack(width+2, exterior=exterior)[1], 3)
            self.assertEqual(pack(width-1, exterior=exterior, enabled=0)[1], 3)
        self.assertEqual(pack(99, forest=False)[1], 3)

    def test_dense_forest_subtrees_preserve_every_plant_and_stay_local(self):
        from native_cook import compact_batches
        fit = dict(rotation=[[1,0,0],[0,1,0],[0,0,1]], origin_ue_m=[0,0,0])
        plants = [dict(id=f'{x}-{y}', position=[x/10,y,0])
                  for x in range(56) for y in (0,12,24,36)]
        def grouped(items):
            return list(compact_batches({('mesh',0,0): items}, fit, capacity=224, forest_packing=True))
        result = grouped(plants)
        self.assertEqual(result, grouped(list(reversed(plants))))
        (_, batch), = result
        self.assertEqual(len(batch), 224)
        self.assertEqual({id(p) for p in batch}, {id(p) for p in plants})
        for i in range(0,224,56):
            self.assertEqual(len({p['position'][1] for p in batch[i:i+56]}), 1)
        self.assertEqual([len(group) for _,group in grouped(plants + [dict(id='last', position=[7,0,0])])],
                         [224,1])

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
        instanced.assert_called_once_with([plants[1], plants[3]], fit, route.level, 7, mesh_path=grass,
                                        greece=False, dense=False, forest=False, distant=False, mesh_cache=True)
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
