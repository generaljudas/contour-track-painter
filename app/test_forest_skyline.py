"""Regression checks for Forest Gravel beyond the editable survey."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import forest_background as background
import forest_relief as hills
import forest_skyline as sky


def route():
    station = np.arange(0., 1001., 5.)
    points = np.column_stack((station, np.zeros_like(station), station*.02))
    return SimpleNamespace(points=points, index=cKDTree(points[:, :2]), station=station,
                           fit=dict(rotation=np.eye(3), origin_ue_m=[0., 0., 0.]))


def plane(grade):
    """Use an analytical gradient independent of the triangulation and sampler."""
    def sample(ground, xy, *, gradients=None):
        if gradients is not None:
            gradients[:] = grade
        return xy @ grade + 37.
    return sample


class ForestUplands(unittest.TestCase):
    def test_full_height_at_far_survey_and_interpolation_outside_it(self):
        track = route()
        rim = track.points.copy()
        rim[:, 1] = 12.
        # End a high, fairly level measured belt well beyond the old fade.
        x, y = np.meshgrid(np.arange(380., 641., 20.), np.arange(156., 317., 20.))
        sampled = np.column_stack((x.ravel(), y.ravel(), (126.+.05*x+.1*y).ravel()))
        line = np.column_stack((np.full(210, 500.), np.arange(317., 527.)))
        xy = np.vstack((sampled[:, :2], line))
        dist, hit = cKDTree(rim[:, :2]).query(xy)
        args = track, rim, xy, dist, rim[hit, 2], sampled
        z = hills.elevations(*args)
        np.testing.assert_array_equal(z, hills.elevations(*args))
        np.testing.assert_allclose(z[:len(sampled)], sampled[:, 2], atol=1.e-8, rtol=0)
        self.assertLess(abs(z[len(sampled)] - (126.+25.+31.6)), 1.)
        self.assertLess(np.abs(np.diff(z[len(sampled):])).max(), 1.)
        self.assertTrue(np.isfinite(z).all())

    def test_no_hills_and_a_single_rim_bin(self):
        rim = np.array([[0., 0., 4.], [1., 0., 6.]])
        xy = np.array([[0., 0.], [0., 16.], [44., 12.]])
        distance = np.linalg.norm(xy, axis=1)
        for samples in (None, [], np.empty((0, 3))):
            z, gap = hills._anchors(rim, xy, distance, np.array([4., 0., 0.]), samples)
            np.testing.assert_allclose(z, [4., 5., 5.])
            self.assertTrue(np.all((gap >= 0.) & (gap <= distance)))

    def test_colour_projection_tracks_game_origin_and_rotation(self):
        t = route()
        t.fit.update(rotation=[[0., 1., 0.], [-1., 0., 0.], [0., 0., 1.]],
                     origin_ue_m=[135., -232., 654.])
        xy = np.array([[249., 162.], [249.+1500., 162.-1500.]])
        tones = np.array([[1., 2.], [3., 4.]])
        atlas = background.Projection(t.fit, tones, 6000., np.array([27., -17.]))
        np.testing.assert_allclose(atlas.uv(xy), [[.5, .5], [.75, .25]])
        np.testing.assert_allclose(atlas.light(xy), [2.5, 2.])
        np.testing.assert_allclose(atlas.light(xy+[atlas.span, 0.]), [2.5, 2.])

    def test_long_routes_keep_the_texture_boundary_beyond_the_last_tree(self):
        t = route()
        t.fit.update(origin_ue_m=[823., 2637., 125.])
        t.points[:, 0] *= 8.
        t.index = cKDTree(t.points[:, :2])
        tones = np.random.default_rng(1).uniform(20., 155., (60, 60))
        atlas = background.fit_map(t, tones)
        for u in (-1., 1.):
            for v in (-1., 1.):
                uv = atlas.uv(t.points[:, :2]+np.array([u, v])*sky.REACH)
                self.assertTrue(np.all((uv > 0.) & (uv < 1.)))
        np.testing.assert_array_equal(atlas.offset, background.fit_map(t, tones).offset)

    def test_background_avoids_a_field_across_the_whole_join(self):
        t = route()
        # Only one candidate has a narrow track flanked by woodland. Its centre
        # is lighter than the field, so a centre-only test would reject it.
        trees = np.array([[240., 250.], [740., -250.]])

        def light(atlas, xy):
            v = np.abs(xy[:, 1])
            if np.allclose(atlas.offset, [-500., 0.]):
                return np.where(v == 250., 123., 36.)
            return np.full(len(xy), 85.)

        with patch('forest_fill.lattice', return_value=trees), patch.object(background.Projection, 'light', light):
            selected = background.fit_map(t, np.zeros((8, 8)))
        np.testing.assert_array_equal(selected.offset, [-500., 0.])

    def test_whole_faces_only_outside_foreground(self):
        t = route()
        vertices = np.array([[100., 130., 3.], [100., 545., -30.],
                             [280., 545., 1.], [280., 410., 6.]])
        faces = np.array([[0, 1, 2], [1, 2, 3]])
        xy = vertices[:, :2]
        far = background.partition(xy, faces, t.index.query(xy)[0], np.full(4, 42.))
        np.testing.assert_array_equal(far, [False, True])

    def test_woodland_join_goes_around_the_clearing(self):
        # All but one band is pale, so the two materials should meet on the dark strip.
        rows = np.arange(140., 361., 20.)
        xy = np.column_stack((np.tile([0., 24.], len(rows)), np.repeat(rows, 2)))
        faces = np.array([[0, 1, 2], [1, 3, 2]])[None]+(2*np.arange(len(rows)-1))[:, None, None]
        faces = faces.reshape(-1, 3)
        for dark in (180., 260., 300.):
            light = np.where(xy[:, 1] == dark, 33., 127.)
            mask = background.partition(xy, faces, xy[:, 1], light)
            seam = np.intersect1d(faces[mask].ravel(), faces[~mask].ravel())
            self.assertEqual(len(seam), 2)
            np.testing.assert_array_equal(xy[seam, 1], [dark, dark])

    def test_automatic_trees_are_present_in_both_original_hafren_levels(self):
        import csv
        from pathlib import Path
        from forest_canopy import SLOTS, WILLOW
        from forest_banks import STONE
        from forest_fill import TREES, COVER
        from native_foliage import TREELINE

        table = Path(__file__).resolve().parents[1]/'docs/stage-performance/assets.csv'
        with table.open(encoding='utf-8-sig') as f:
            inventory = list(csv.DictReader(f))
        paths = set(SLOTS)
        self.assertEqual({s.rsplit('/', 1)[1] for s in paths-{WILLOW}}, {'SM_'+name for name in TREES})
        self.assertTrue(set(sky.HILLSIDE) <= set(sky.SPRUCE_MESHES) <= paths)
        for world in ('Hafren North', 'Hafren South'):
            live = {r['asset'] for r in inventory if r['world'] == world and int(r['instances']) > 0}
            self.assertFalse({s.rsplit('/', 1)[1] for s in paths | {STONE}}-live, world)
            self.assertFalse({'SM_'+name for name in COVER}-live, world)
        self.assertEqual(sky.HILLSIDE, tuple('/Game/Foliage/Trees/SpruceWales/SM_SpruceWales'+n
                                            for n in ('05', '06')))
        self.assertEqual(TREELINE, '/Game/Environments/RallyShared/Meshes/SM_TreelineBasePlane_Centered')
        self.assertEqual(sky.MATERIALS, tuple('/Game/Environments/RallyShared/MaterialInstances/'+name
                                             for name in ('M_Treeline_Wales', 'M_Treeline_Wales_SmallFar')))

    def test_panel_seating_facing_and_range(self):
        t = route()
        sample = plane([.21, -.09])
        with patch.object(sky, 'sample_heights', sample):
            groups = sky.candidates(t, None, lambda xy: np.full(len(xy), 41.))
            self.assertEqual(groups, sky.candidates(t, None, lambda xy: np.full(len(xy), 41.)))
        self.assertEqual(set(groups), set(sky.MATERIALS))
        self.assertTrue(all(groups.values()))
        panels = [p for g in groups.values() for p in g]
        self.assertLessEqual(len(panels), sky.PANEL_LIMIT)
        bases = np.array([p['position'] for p in panels])
        width = np.array([p['scale'] for p in panels])
        axes = np.array([p['axes'] for p in panels])
        height = width*axes[:, 2, 2]
        xy = bases[:, :2]
        distance, road = t.index.query(xy)
        self.assertGreaterEqual(distance.min(), 390.)
        self.assertLessEqual(distance.max(), sky.REACH)
        facing = np.sum((t.points[road, :2]-xy)*axes[:, 1, :2], axis=1)/distance
        self.assertGreater(np.abs(facing).min(), .75)
        for u in np.linspace(-.5, .5, 13):
            d = sample(None, xy+u*axes[:, 0, :2]*width[:, None])-bases[:, 2]
            self.assertTrue(np.all((d > 0.) & (d <= height*.42)))

    def test_spruce_avoids_fields_scarps_and_driving_corridor(self):
        t = route()
        def shade(xy):
            return np.full(len(xy), 31.)

        def field(xy):
            return np.full(len(xy), 141.)

        with patch.object(sky, 'sample_heights', plane([.01, .04])), patch.object(sky, 'SPRUCE_LIMIT', 205):
            plants = sky._spruce(t, None, shade)
            self.assertEqual(len(plants), 205)
            self.assertEqual(plants, sky._spruce(t, None, shade))
            self.assertEqual(sky._spruce(t, None, field), [])
        self.assertEqual({p['mesh'] for p in plants}, {0, 1})
        xy = np.array([p['position'][:2] for p in plants])
        distance = t.index.query(xy)[0]
        self.assertGreaterEqual(distance.min(), 205.)
        self.assertLessEqual(distance.max(), 815.)
        self.assertLess(xy[:, 1].min(), -250.)
        self.assertGreater(xy[:, 1].max(), 250.)
        with patch.object(sky, 'sample_heights', plane([.85, 0.])):
            self.assertEqual(sky._spruce(t, None, shade), [])
            self.assertFalse(any(sky.candidates(t, None, shade).values()))

    def test_sparse_spruce_in_nearby_clearings_only_on_rising_faces(self):
        t = route()

        def clearing(xy):
            return np.full(len(xy), 100.)

        with patch.object(sky, 'sample_heights', plane([0., 0.])):
            self.assertEqual(sky._spruce(t, None, clearing), [])
        with patch.object(sky, 'sample_heights', plane([0., .31])):
            plants = sky._spruce(t, None, clearing)
        self.assertTrue(plants)
        xy = np.array([p['position'][:2] for p in plants])
        d = t.index.query(xy)[0]
        self.assertGreaterEqual(d.min(), sky.SPRUCE_START_M)
        self.assertLess(d.min(), 235.)
        self.assertLessEqual(d.max(), 541.)
        self.assertGreater(xy[:, 1].min(), 0.)

    def test_billboard_shading_is_local_to_distant_spruce(self):
        import forest_canopy as canopy
        self.assertEqual(len(canopy.HILL_TUNING), 4)
        for mesh, slots in canopy.SLOTS.items():
            for source in slots:
                regular = canopy.destination('Lab', source)
                distant = canopy.destination('Lab', source, skyline=True)
                if mesh in sky.SPRUCE_MESHES and source.endswith('Billboard'):
                    self.assertTrue(distant.startswith('/Game/Stagegen/Lab/ForestHills/'))
                    self.assertNotEqual(regular, distant)
                    self.assertLess(canopy.HILL_TUNING[source]['BaseColorIntensity'],
                                    canopy.TUNING[source]['BaseColorIntensity'])
                else:
                    self.assertEqual(regular, distant)

    def test_only_outer_automatic_spruce_can_switch_detail(self):
        t = route()
        assets = [dict(path=s) for s in sky.SPRUCE_MESHES]+[dict(path='/unknown')]
        items = [(0, 230., 'manual'), (1, 204., 'forest-edge-2-10'), (2, 160., 'forest-edge-1-1'),
                 (3, 205., 'forest-edge-2-11'), (4, 340., 'forest-edge-2-12'), (0, 261., 'forest-edge-2-13')]
        original = [dict(id=k, mesh=i, position=[80., y, 1.]) for i, y, k in items]
        near, far = sky.separate_outer(t, original, assets)
        self.assertEqual(far, [original[3], original[5]])
        self.assertCountEqual(near+far, original)

    def test_only_large_bank_clumps_receive_a_longer_fade(self):
        from forest_fill import MARK
        from native_foliage import FOREST_GRASS
        from new_stage_cook import encode_cells

        t = route()
        t.level = 'Test'
        t.width = [5.5]
        t.road = dict(surface='fine_gravel')
        rows = [('manual', 4.), (MARK+'bank0-1', 1.7), (MARK+'slope0-1', 3.2),
                (MARK+'bank1-1', 3.4), (MARK+'verge1-1', 2.4)]
        plants = [dict(id=key, scale=k, mesh=0, position=[120.+i, 8., 0.]) for i, (key, k) in enumerate(rows)]
        observed = {}

        def encoded(batch, fit, level, index, **kwargs):
            for p in batch:
                observed[p['id']] = kwargs.get('extended', False)
            return b'cell', dict(copy_id=str(index), instances=len(batch))

        with patch('native_foliage.encode', side_effect=encoded):
            groups, _ = encode_cells(plants, [dict(path=FOREST_GRASS)], t.fit, t, False, lambda _: None,
                                     forest=True)
        self.assertEqual(observed, {k: i >= 2 for i, (k, _) in enumerate(rows)})
        self.assertEqual(len(groups), 2)
        for record in groups:
            self.assertTrue(all(observed[key] == record.get('bank_grass', False)
                                for key in record['placement_ids']))
            self.assertNotIn('stream_with_route', record)

    def test_distant_groups_stay_with_route_and_keep_all_placements(self):
        from new_stage_cook import encode_cells
        from native_foliage import TREELINE
        t = route()
        t.level = 'Test'
        t.width = [6.]
        plants = [dict(id=str(i), mesh=0, position=[i % 30, 512.+i//30, 0.]) for i in range(510)]

        def encoded(batch, fit, level, index, **kwargs):
            self.assertTrue(kwargs['dense'] and kwargs['proxy'] and kwargs['forest'])
            self.assertFalse(kwargs.get('mesh_cache'))
            self.assertEqual(kwargs['distant'], kwargs['mesh_path'] == sky.HILLSIDE[0])
            return b'cell', dict(copy_id=str(index), instances=len(batch))

        with patch('native_foliage.encode', side_effect=encoded) as writer:
            for mesh, line in ((TREELINE, sky.LINE), (sky.HILLSIDE[0], None)):
                groups, files = encode_cells(plants, [dict(path=mesh)], t.fit, t, False, lambda _: None,
                                             forest=True, exterior=True, proxies=True, welsh_line=line)
                self.assertEqual(len(files), len(groups))
                self.assertTrue(all(r['stream_with_route'] for r in groups))
                self.assertEqual(sorted(r['instances'] for r in groups), [62, 448])
                self.assertCountEqual([i for r in groups for i in r['placement_ids']], [p['id'] for p in plants])
                self.assertEqual(writer.call_args.kwargs.get('welsh_line'), line)

    def test_only_distant_welsh_spruce_uses_the_fourth_lod(self):
        import native_foliage as native
        import struct
        from stagegen.extract.unversioned import Reader
        mesh = struct.pack('<i', -47)
        body = native._hdr_for([31, 36, 74], [114, 119, 216])+b'prefix'+mesh+b'tail'
        with patch.object(native, 'game', return_value=SimpleNamespace(build='26756580')):
            for forest, lod in ((False, 3), (True, 4)):
                changed = native._proxy_body(body, -47, False, forest=forest)
                rd = Reader(changed)
                self.assertEqual(rd.header_full(), ([31, 32, 36, 74], [114, 119, 216]))
                self.assertEqual(changed[rd.p:], b'prefix'+struct.pack('<i', lod)+mesh+b'tail')
                self.assertEqual(native._proxy_body(body, -47, True, forest=forest), body)
                with self.assertRaisesRegex(ValueError, 'Ambiguous'):
                    native._proxy_body(body+mesh, -47, False, forest=forest)

    def test_unsupported_treeline_combinations_fail_before_asset_access(self):
        import native_foliage as native
        options = dict(mesh_path=native.TREELINE, welsh_line=sky.LINE, dense=True, forest=True, proxy=True)
        with patch.object(native, 'variant_template', side_effect=AssertionError('unexpected asset access')):
            for change in (dict(forest=False), dict(proxy=False), dict(legacy_order=True), dict(pavement=True),
                           dict(mesh_cache=True), dict(dense=False), dict(greece=True), dict(welsh_line=None),
                           dict(mesh_path=sky.HILLSIDE[0]), dict(welsh_line=native.GREECE_LINE)):
                with self.subTest(**change), self.assertRaisesRegex(ValueError, 'Welsh'):
                    native.encode([{}], {}, 'Test', 0, **dict(options, **change))

    def test_forest_pavement_and_other_drafts_keep_their_writers(self):
        from new_stage_cook import writers
        self.assertNotIn('forest_skyline', writers())
        self.assertNotIn('forest_skyline', writers(forest=True, pavement=True))
        self.assertEqual(writers(forest=True, pavement=True)['forest'], 11)
        self.assertEqual(writers(forest=True)['forest_skyline'], hills.VERSION)
        self.assertEqual(writers(forest=True)['forest'], 12)
        self.assertEqual(writers(forest=True)['forest_banks'], 1)
        self.assertNotIn('forest_banks', writers(forest=True, pavement=True))
        self.assertNotIn('forest_banks', writers(wear=True))
        self.assertEqual(writers(forest=True)['gravel_surface'], 'hafren-gravel-v4')
