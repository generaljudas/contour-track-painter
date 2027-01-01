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
        self.assertTrue(any(p['y'] < 0. for p in rows))
        for p in rows:
            # The 2:1 face can support fitted bank grass. Keep all other
            # layers, especially trees and loose stones, off that cliff.
            if p['y'] < 0.:
                self.assertTrue(p['id'].startswith(forest.MARK+'slope'))
                self.assertEqual(p['asset'], 'WildGrass01')
                self.assertLess(p['y'], -2.1-4.1)
            else:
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
            for old in (3, 4, 8, 11):
                self.assertTrue(requires_rebuild(dict(job, writers=dict(job['writers'], forest=old))))
            self.assertEqual(job['writers']['gravel_surface'], 'hafren-gravel-v4')
            self.assertNotIn('forest', writers())

    def test_forest_requires_full_route_before_cooking_the_surround(self):
        from new_stage_cook import _inputs
        route = SimpleNamespace(level='ContourLidar0123456789ab', road=dict(
            surface='fine_gravel', station=[0., 98.288]), metadata={})
        forest_doc = dict(far_away=dict(preset=FOREST_PRESET))
        window = dict(from_m=40., to_m=58.288)
        self.assertIsNone(_inputs(forest_doc, route))
        with self.assertRaisesRegex(ValueError, 'Welsh Forest'):
            _inputs(dict(forest_doc, test_window=window), route)
        route.metadata['test_window'] = window
        for doc in (forest_doc, dict(forest_doc, test_window=None)):
            with self.assertRaisesRegex(ValueError, 'Welsh Forest'):
                _inputs(doc, route)
        self.assertIsNotNone(_inputs(dict(far_away=dict(preset='elatia_360')), route))

    def test_banked_placement_uses_installed_forest_ground_cover(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from camber_scenery import Ground, ground_cover, transfer

        def clone(patch_cell):
            return patch_cell('level/_Generated_/cell.umap', b'cell')

        def dress(raw, ground, counts, *, roots, forest=False, stones=None, wall=None, slope=None):
            self.assertIsNone(slope)
            self.assertTrue(roots)
            self.assertIsNone(stones)
            self.assertIsNone(wall)
            return b'fitted' if ground_cover('/fixture/SM_Ribwort_01', forest=forest) else raw

        for horizon, expected in ((dict(preset=FOREST_PRESET), b'fitted'),
                                  (dict(preset='elatia_360'), b'cell'), (None, b'cell')):
            parent = SimpleNamespace(audit=dict(horizon=horizon))
            with self.subTest(horizon=horizon), TemporaryDirectory() as temp, \
                    patch.object(Ground, 'visible'), patch('camber_scenery.dress', side_effect=dress):
                result, _ = transfer(parent, Path(temp), None, clone, visible=(b'old', b'new'))
                self.assertEqual(result, expected)

    def test_steep_tuft_flags_round_trip_through_two_camber_only_edits(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from camber_scenery import Ground, transfer, slope_inventory
        from forest_fill import MARK
        from native_foliage import FOREST_GRASS

        def clone(patch_cell):
            return patch_cell('level/_Generated_/grass.umap', b'fresh')

        def fit(raw, ground, counts, **options):
            self.assertEqual(raw, b'fresh')
            self.assertEqual(options['slope'], [False, True, False])
            return b'fitted'

        horizon = dict(preset=FOREST_PRESET)
        record = dict(mesh=FOREST_GRASS, copy_id='grass',
                      placement_ids=['manual', MARK+'slope0-25', MARK+'bank1-73'])
        with TemporaryDirectory() as td, patch.object(Ground, 'visible'), \
                patch('camber_scenery.dress', side_effect=fit):
            parent = SimpleNamespace(audit=dict(horizon=horizon, records=[record]))
            for index in range(3):
                dest = Path(td)/str(index)
                dest.mkdir()
                data, report = transfer(parent, dest, None, clone, visible=(b'old', b'bank'))
                self.assertEqual(data, b'fitted')
                self.assertEqual(report['slope_slots'], {'grass': [3, [1]]})
                parent = SimpleNamespace(source=dest, audit=dict(horizon=horizon, camber=dict(scenery=report)))
        with self.assertRaisesRegex(ValueError, 'inventory'):
            slope_inventory({}, dict(slope_slots={'grass': [3, [3]]}))

    def test_banked_refresh_rejects_a_forest_desert_swap(self):
        from banked_paint import validate_refresh
        from scene import fingerprint
        doc = dict(stage='example', revision='road', added=[dict(id='manual')])
        for a, b in ((FOREST_PRESET, 'elatia_360'), ('elatia_360', FOREST_PRESET)):
            previous = dict(doc, far_away=dict(preset=a))
            with self.assertRaisesRegex(ValueError, 'far_away'):
                validate_refresh(previous, dict(doc, far_away=dict(preset=b)), fingerprint(previous))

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
        self.assertFalse(_has_continuous_dunes(audit))
        audit['ground_style']['surface_trial']['profile'] = 'hafren-gravel-v4'
        self.assertFalse(_has_continuous_dunes(audit))
        audit['horizon']['forest_version'] = 6
        self.assertFalse(_has_continuous_dunes(audit))
        from forest_background import BACKGROUND, REACH
        from forest_relief import VERSION
        from forest_skyline import HILLSIDE, MATERIALS
        audit['horizon']['forest_version'] = VERSION
        self.assertFalse(_has_continuous_dunes(audit))
        audit['horizon'].update(woodland_material=BACKGROUND, woodland_triangles=20, treeline_reach_m=REACH,
                                welsh_treelines={k: 20 for k in MATERIALS},
                                welsh_spruce={k: 15 for k in HILLSIDE}, spruce_proxies=30)
        self.assertTrue(_has_continuous_dunes(audit))
        for key in ('woodland_material', 'woodland_triangles', 'treeline_reach_m',
                    'welsh_treelines', 'welsh_spruce', 'spruce_proxies'):
            self.assertFalse(_has_continuous_dunes(dict(audit, horizon=dict(audit['horizon'], **{key: None}))))
        for counts in ({'unverified': 30}, {HILLSIDE[0]: 30, HILLSIDE[1]: -1},
                       {HILLSIDE[0]: 13, HILLSIDE[1]: 10}):
            self.assertFalse(_has_continuous_dunes(dict(audit, horizon=dict(audit['horizon'], welsh_spruce=counts))))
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

    def test_grass_palette_is_local_to_each_forest_and_preview(self):
        from native_foliage import FOREST_STEMS, overrides
        from forest_grass import TUNING, destination, preview_gain, STEMS
        self.assertNotIn(FOREST_STEMS, overrides(True, False))
        self.assertEqual(overrides(True, True)[FOREST_STEMS][1], STEMS)
        for source in TUNING:
            dst = destination('ForestA', source)
            self.assertEqual(dst.rsplit('/', 1)[1], source.rsplit('/', 1)[1])
            self.assertTrue(dst.startswith('/Game/Stagegen/ForestA/ForestGrass/'))
            self.assertNotEqual(dst, destination('ForestB', source))
            self.assertTrue(all(0 < v < 1 for v in preview_gain(source)))
            self.assertIn(source, [v[1] for v in overrides(True, True).values()])

    def test_ribwort_uses_the_leaf_mask_in_forest_preview(self):
        import io
        from PIL import Image
        import driver_preview as preview
        path = '/Game/Foliage/GroundCover/Ribwort/SM_Ribwort_01'
        atlas = np.array([[[82, 81, 47, 0], [61, 63, 25, 255]]], dtype=np.uint8)
        sections = [dict(material='/Game/Foliage/GroundCover/Ribwort/MI_Ribwort')]
        preview._png.cache_clear()
        self.addCleanup(preview._png.cache_clear)
        with patch.object(preview, 'catalog', return_value={path: dict(group='Grass')}), \
                patch.object(preview, 'display_model', return_value=dict(sections=sections)), \
                patch.object(preview, 'texture', return_value=atlas) as read:
            data = preview.colour(path, 0, True, True)
        read.assert_called_once_with('/Game/Foliage/GroundCover/Ribwort/T_Ribwort_A')
        np.testing.assert_array_equal(np.asarray(Image.open(io.BytesIO(data))), atlas)

    def test_canopy_preserves_bark_and_covers_tree_distance_slots(self):
        import forest_canopy as fc
        self.assertEqual(len(fc.SLOTS), 8)
        for mesh, slots in fc.SLOTS.items():
            self.assertEqual(len(slots), 1 if mesh == fc.WILLOW else 7)
            for source in slots:
                if 'BarkMat' in source:
                    self.assertNotIn(source, fc.TUNING)
                    continue
                self.assertTrue(all(0 < v < 1 for v in fc.preview_gain(source)))
                self.assertNotEqual(fc.destination('ForestA', source), fc.destination('ForestB', source))
                self.assertEqual(fc.destination('ForestA', source).split('/')[-1], source.split('/')[-1])

    def test_canopy_keeps_existing_scalars_and_rejects_unexpected_layouts(self):
        import struct
        from forest_canopy import _scalars
        from stagegen.extract.unversioned import Reader
        prefix = bytes.fromhex('0a020902020205020903feffffff')
        tail = bytes(37)+b'untouched'
        body = prefix + struct.pack('<I', 1) + tail
        settings = {'BaseColorIntensity': 1.25, 'Subsurface Intensity': .75}
        saved, names = _scalars(body, ['Old'], settings)
        self.assertEqual(names, ['Old', *settings])
        self.assertEqual(saved[:len(prefix)], prefix)
        r = Reader(saved, len(prefix))
        self.assertEqual(r.u32(), 3)
        for i, v in enumerate(settings.values(), 1):
            self.assertEqual(r.header_full(), ([0, 1, 2], []))
            self.assertEqual(r.header_full(), ([0, 1, 2], []))
            self.assertEqual(struct.unpack('<IIBif', r.raw(17)), (i, 0, 2, -1, v))
            self.assertEqual(r.raw(16), bytes(16))
        self.assertEqual(saved[r.p:], tail)
        for bad, keys in ((body, list(settings)), (body[:-42], []), (bytes(2)+body[2:], [])):
            with self.assertRaises(ValueError):
                _scalars(bad, keys, settings)

    def test_forest_grade_preserves_the_post_process_tail(self):
        import struct
        import forest_light as light
        from stagegen.build.writers import _hdr_for
        from stagegen.extract.unversioned import Reader
        from new_stage_cook import writers
        self.assertNotIn('forest', writers())
        self.assertGreaterEqual(writers(forest=True)['forest'], 8)
        outer = _hdr_for([0, 7, 39, 47], [38])
        fields = [*light._FLAGS, *light._VALUES]
        payload = bytes([1])*25+bytes(range(123))
        source = outer+_hdr_for(fields, light._ZERO)+payload
        result = light._graded(source)
        self.assertEqual(result, light._graded(result))
        r = Reader(result, len(outer))
        self.assertEqual(r.header_full(), (sorted(fields+[4, 6, 258, 260]), light._ZERO))
        self.assertEqual(r.raw(27), b'\x01'*27)
        self.assertEqual(struct.unpack('<8d', r.raw(64)), (1., 1., 1., light.CONTRAST, *light.GAIN, 1.))
        self.assertEqual(result[r.p:], payload[25:])
        for bad in (source[:-1], source+b'x', outer+_hdr_for(fields[1:], light._ZERO)+payload,
                    outer+_hdr_for(fields, [])+payload, result[:-124]+b'\x00'+result[-123:]):
            with self.assertRaises(ValueError):
                light._graded(bad)

    def test_refuse_donor_shadows_or_unisolated_probes(self):
        import forest_light
        stage = SimpleNamespace(name='/Game/Levels/ContourLidarabcdefabcdef')
        with patch.object(forest_light, 'Package', return_value=stage), \
                patch('sand_transition._sun', return_value=(1, b'', True)) as check, \
                patch('sand_transition.isolate_sky', return_value=b'changed'):
            with self.assertRaisesRegex(ValueError, 'Isolate'):
                forest_light.apply(b'world', '26756580')
            check.return_value = (1, b'', False)
            with self.assertRaisesRegex(ValueError, 'Isolate'):
                forest_light.apply(b'world', '26756580')
            for name in ('WalesS4HafrenSouth', 'ContourLidar', 'ContourLidarabcdefabcdef_Extra'):
                stage.name = '/Game/Levels/'+name
                with self.assertRaisesRegex(ValueError, 'Unsupported'):
                    forest_light.apply(b'world', '26756580')

    def test_forest_gravel_changes_only_local_diffuse_rgb(self):
        from ground_masks import FOREST_ROAD, forest_road, gravel_parameters, GRAVEL_RETURN

        soil = '/Game/Stagegen/ContourLidar0123456789ab/ContinuousGround/MI_Soil'
        target = forest_road(soil)
        self.assertNotEqual(target, FOREST_ROAD)
        self.assertEqual(target.rsplit('/', 1)[1], FOREST_ROAD.rsplit('/', 1)[1])
        self.assertNotEqual(target, forest_road(soil.replace('6789ab', '6789cd')))
        for bad in [FOREST_ROAD, soil.replace('MI_Soil', 'MI_Sand'), soil.replace('0123', 'abcd/../'),
                    soil.replace('ContourLidar0123456789ab', 'WalesS4HafrenSouth')]:
            with self.assertRaises(ValueError):
                forest_road(bad)
        changes = gravel_parameters()
        self.assertEqual(set(changes), {'Layer1Color', 'Layer2Color'})
        self.assertTrue(0 < GRAVEL_RETURN < 1)
        for before, after in changes.values():
            self.assertEqual(before[3], after[3])
            np.testing.assert_allclose(np.array(after[:3])/before[:3], GRAVEL_RETURN)

    def test_local_material_parameter_layout_is_checked(self):
        import struct
        from forest_material import _parameters
        keys = ['scalar', 'vector']
        token = lambda i: struct.pack('<IIBi', i, 0, 2, -1)
        body = token(0) + struct.pack('<f', 2) + b'gap' + token(1) + struct.pack('<4f', 1, 1, 1, 0)
        settings = {'scalar': (2., .4), 'vector': ((1., 1., 1., 0.), (1., .8, .5, 0.))}
        self.assertEqual(_parameters(body, keys, settings),
                         token(0) + struct.pack('<f', .4) + b'gap' + token(1) + struct.pack('<4f', 1, .8, .5, 0))
        for changed in (body[:-1], body + token(0), body[2:], body[:13] + struct.pack('<f', .1) + body[17:]):
            with self.assertRaises(ValueError):
                _parameters(changed, keys, settings)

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

    def test_measured_hills_keep_their_coordinates_in_the_forest_grid(self):
        from test_horizon import road
        data = road()
        # Near samples retain full height. Interior and out-of-range samples
        # must be filtered without shifting the remaining heights by a row.
        measured = np.array([[28., 42., 11.], [-14., -56., -7.]])
        data['survey_hills'] = [measured[0].tolist(), [0., 0., 80.],
                                [42., 420., 300.], measured[1].tolist()]
        route = SimpleNamespace(points=np.asarray(data['centre']), road=data)
        vertices, faces, _, report = prepare_terrain(route, forest=True)(0)
        self.assertEqual(report['open_survey_edges'], 0)
        for sample in measured:
            distance = np.linalg.norm(vertices[:, :2]-sample[:2], axis=1)
            nearest = distance.argmin()
            np.testing.assert_allclose(vertices[nearest], sample, rtol=0, atol=1.e-7)
            self.assertTrue(np.any(faces == nearest))
            self.assertEqual(np.count_nonzero(distance <= 10.), 1)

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
