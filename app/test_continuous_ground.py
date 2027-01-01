"""Synthetic checks for the continuous dirt preset, with no game files."""
from types import SimpleNamespace
import unittest

import numpy as np

import project  # configure the portable engine before importing its mesh codec
from continuous_ground import _layers, _profile, shared_normals, terrain_uv
from cook import arrays
from elatia_road_shoulder import attrs
from ground_masks import _pages, control_maps, MIPS, PAGE_BYTES
from horizon import GREECE_PRESET
from lidar_scene import build_scene
from procmesh import make_sections, ORIGIN, write_section
from scipy.spatial import cKDTree


def sample():
    x = np.arange(12.) * 2
    y = np.array([0., 0., 0., 0., 0., .25, .8, 1.7, 3., 4.6, 6.45, 8.45])
    offsets = np.arange(-16., 17.)
    centre = np.column_stack((x, y, x*.1))
    heights = centre[:, 2, None] + np.maximum(np.abs(offsets) - 3, 0.)**1.3 * .09
    road, _ = build_scene(dict(center=centre, offsets=offsets, heights=heights,
                               width_m=6., surface='gravel'), decorate=False)
    track = SimpleNamespace(road=road, station=np.asarray(road['station']), points=centre,
                            fit=dict(origin_ue_m=ORIGIN))
    parts = [write_section(v, f, name == 'road', 7) for name, v, f in
             make_sections(dict(road, mesh=road['driving_mesh']), [])]
    core, shoulder, verge = map(attrs, parts)
    ground = np.concatenate((shoulder, verge))
    faces = np.vstack((arrays(parts[1])[1], arrays(parts[2])[1]+len(shoulder)))
    return track, core, ground, faces


class GravelUVTests(unittest.TestCase):
    def test_large_forward_name_table_cannot_alias_an_unaligned_cell_reference(self):
        import struct
        from forest_streaming import asset_refs, STREAMING_PREFIX
        names = ['']*48129
        names[188], names[1294] = '/Game/Levels/Example', 'Example'
        names[48128] = names[188]+'/_Generated_/Cell'
        data = bytearray(111)
        struct.pack_into('<IIII', data, 13, 188, 0, 1294, 0)
        data[33:79] = b'PersistentLevel.WorldSettings.WorldPartition_0'
        struct.pack_into('<IIIIII', data, 79, 48128, 0, 1294, 0, 0, 48128)
        export = SimpleNamespace(name=STREAMING_PREFIX+'Cell')
        pkg = SimpleNamespace(names=names, export_bytes=lambda e:bytes(data), mapped=lambda i,n:names[i])
        self.assertEqual(struct.unpack_from('<Q', data, 12)[0], 48128)
        self.assertEqual(asset_refs(pkg, export), (names[48128], 'Example', 87))
        struct.pack_into('<I', data, 99, 188)
        with self.assertRaises(ValueError):
            asset_refs(pkg, export)

    def test_stream_remap_does_not_reinterpret_bytes_already_written(self):
        import struct
        from stagegen.build.wp_dup import _remap_stream
        buf = bytearray(struct.pack('<QQQQ', 217, 1294, 217, 0))
        _remap_stream(buf, 217, 217*256)
        self.assertEqual(struct.unpack('<QQQQ', buf), (217*256, 1294, 217*256, 0))

    @staticmethod
    def strip(rows, pitch):
        y, x = np.mgrid[:rows, -3:4]
        points = np.column_stack((x.ravel(), y.ravel()*pitch, (y.ravel() % 4)*.01))*100.
        start = np.arange(rows*7).reshape(rows, 7)[:-1, :-1].ravel()
        triangles = start[:, None, None]+np.array([[0, 1, 7], [7, 1, 8]])
        return write_section(points, triangles.reshape(-1, 3), True, 7)

    def test_long_lane_keeps_phase_and_interpolation_at_every_seam(self):
        from gravel_uv import local_section
        from camber_geometry import _shading_groups
        old = self.strip(7500, 1.875)
        updated, count = local_section(old)
        self.assertGreater(count, 0)
        a, b = attrs(old), attrs(updated)
        before, after = arrays(old)[1], arrays(updated)[1]
        for field in ('position', 'normal', 'tangent', 'color'):
            np.testing.assert_array_equal(a[field][before], b[field][after])
        original, local = a['uv'][before], b['uv'][after]
        np.testing.assert_array_equal(local[:, :, ::2], original[:, :, ::2])
        delta = original-local
        np.testing.assert_allclose(delta, np.rint(delta), rtol=0, atol=1.e-10)
        np.testing.assert_allclose(np.diff(delta, axis=1), 0., rtol=0, atol=1.e-10)
        # Adjacent station pairs on the same wheel line, in all four layers.
        for channels, lost in ((original, True), (local, False)):
            step = np.diff(channels[::2, :2, 1::2].astype(np.float16), axis=1)
            self.assertTrue(np.all((step == 0).any(axis=0) == lost))
        self.assertLess(np.abs(local[:, :, 1::2]).max(), 9.)
        active = np.zeros(len(b), bool)
        self.assertEqual(len(a), len(b)-count)
        # Both copies of the first seam vertex must shade as a single fan.
        first = np.flatnonzero(delta[:, 0, 1])[0]
        copies = np.unique(after[before == before[first, 0]])
        self.assertEqual(len(copies), 2)
        active[copies[0]] = True
        groups = _shading_groups(b, active)
        self.assertTrue(active[copies].all())
        self.assertEqual(groups[copies[0]], groups[copies[1]])

    def test_banked_gravel_uses_one_frame_across_tiles_and_materials(self):
        from camber_geometry import _match_gravel_frames
        lane = attrs(self.strip(4, 2.)).copy()
        lane['uv'][6, 0] = 1.
        edge = lane[[0, 0, 6, 7, 13, 14, 20, 21, 27]].copy()
        edge['uv'][1, 1::2] += [16, 8, 1, 1]
        edge['uv'][2, 0] = 0.
        edge['normal'][3] *= -1
        edge['tangent'][4] *= -1
        edge['uv'][5, 0] += 1
        edge['uv'][6, 1] += .25
        edge['position'][7, 1] += .01
        fitted, out = lane.copy(), edge.copy()
        fitted['normal'] = (0., .6, .8)
        fitted['tangent'] = (0., .8, -.6)
        out['position'][8, 2] += 1
        expected = out.copy()
        for field in ('normal', 'tangent'):
            expected[field][:3] = fitted[field][[0, 0, 6]]
        before = fitted.tobytes()
        _match_gravel_frames(lane, edge, fitted, out)
        self.assertEqual(fitted.tobytes(), before)
        self.assertEqual(out.tobytes(), expected.tobytes())

    def test_only_editor_changes_the_pinned_gravel_writer(self):
        from new_stage_cook import writers
        current = writers()
        from gravel_uv import VERSION
        self.assertEqual(current.pop('gravel_uv'), VERSION)
        self.assertEqual(current.pop('gravel_surface'), 'elatia-blend-v1')
        self.assertEqual(writers(wear=True)['gravel_surface'], 'elatia-wear-v5')
        self.assertEqual(writers(wear=True, joined_gravel=True)['gravel_banks'], 4)
        self.assertEqual(writers(wear=True)['surround'], 27)
        for key, version in (('verge_contact', 1), ('gravel_banks', 3),
                             ('desert_stands', 1), ('desert_cuts', 3), ('desert_audience', 1),
                             ('cut_surface', 5)):
            self.assertEqual(writers(wear=True)[key], version)
            self.assertNotIn(key, writers(forest=True))
            self.assertNotIn(key, writers())
        self.assertEqual(current.pop('instance_bounds'), 3)
        pinned = writers(driver_trial=True)
        self.assertEqual(pinned.pop('replay'), 4)
        self.assertEqual(current.pop('replay'), 5)
        self.assertEqual(current.pop('surround'), 15)
        self.assertEqual(pinned.pop('surround'), 4)
        self.assertEqual(current, pinned)

    def test_small_lane_stays_byte_identical(self):
        from gravel_uv import local_section
        raw = self.strip(6, 2.)
        self.assertEqual(local_section(raw), (raw, 0))

    def test_gravel_writer_leaves_shared_material_shoulder_and_trim_intact(self):
        from hashlib import sha256
        from unittest.mock import patch
        from gravel_uv import apply, local_section
        lane = self.strip(100, 2.)
        shoulder = self.strip(110, 2.)
        trim = self.strip(120, 2.)
        changed = local_section(lane)[0]
        self.assertNotEqual(lane, changed)
        report = dict(road_section_sha256=sha256(lane).hexdigest(), roadside_material='Trim')
        def component(pk, _):
            return 0, b'', [changed if pk.d else lane, shoulder, trim], b'', np.ones(7), [-1,-1,-2], b''
        def rewrite(pk, values):
            self.assertEqual(values[0][4:4+len(changed)+len(shoulder)+len(trim)], changed+shoulder+trim)
            return values[0]
        with patch('stagegen.extract.zen.Package', lambda data:SimpleNamespace(d=data,exports=[])), \
                patch('cook.component', component), patch('stagegen.build.zen_write.rewrite_package', rewrite):
            apply(b'', report)
            self.assertEqual([s['section'] for s in report['gravel_uv']['sections']], [0])
            with self.assertRaisesRegex(ValueError, 'driving lane'):
                apply(b'', report)

    def test_lane_and_trim_share_local_texture_coordinates(self):
        from gravel_uv import local_section
        t, road, ground, faces = sample()
        road = road.copy()
        road['uv'][:, 1::2] += [2134., 1067., 76.824, 76.824]
        normals, _ = shared_normals(road, ground)
        alpha, uv = _profile(t, road, ground['position'], 5.5)
        for name, part, _ in _layers(road, ground, faces, normals, alpha, uv):
            if name == 'soil':
                continue
            changed, _ = local_section(part)
            a, b = attrs(part)[arrays(part)[1]], attrs(changed)[arrays(changed)[1]]
            np.testing.assert_array_equal(a['uv'][:, :, ::2], b['uv'][:, :, ::2])
            np.testing.assert_allclose(np.diff(a['uv'], axis=1), np.diff(b['uv'], axis=1), atol=1.e-10)
            self.assertLess(np.abs(b['uv'][:, :, 1::2]).max(), 9.)


class ContinuousGroundTests(unittest.TestCase):
    def test_elatia_mask_scale_is_one_inherited_scalar(self):
        from ground_masks import _field_payload, ELATIA_FIELD_M
        from stagegen.extract.unversioned import Reader

        raw = _field_payload(-2, ELATIA_FIELD_M)
        reader = Reader(raw)
        self.assertEqual(reader.header_full(), ([10, 20, 39], []))
        self.assertEqual((reader.i32(), reader.i32()), (-2, 1))
        self.assertEqual(reader.header_full(), ([0, 1], [2]))
        self.assertEqual(reader.header_full(), ([0, 1, 2], []))
        self.assertEqual((reader.i32(), reader.i32(), reader.u8(), reader.i32()), (0, 0, 2, -1))
        self.assertEqual(reader.f32(), ELATIA_FIELD_M)
        self.assertEqual(len(raw)-reader.p, 19)

    def test_joined_sketch_gravel_stays_between_nearby_bends(self):
        from continuous_ground import gravel_phase, joined_width
        from new_stage_cook import writers
        # Two parallel legs with a 10 m pocket between their edges.
        line = np.arange(0., 101.)
        rows = np.array([[[x, y+offset, 0.] for offset in range(-3, 4)]
                         for y in (0., 16.) for x in line])
        road = dict(driving_mesh=dict(vertices=rows.reshape(-1, 3)))
        p = np.array([[50., 8., 0.], [50., -8., 0.], [50., 8., 18.], [50., -11., 0.]])
        phase = gravel_phase(road, p, 5.5)
        self.assertEqual(phase[0], 0.)
        self.assertAlmostEqual(phase[1], .15625)
        np.testing.assert_array_equal(phase[2:], 1.)
        self.assertEqual(gravel_phase(road, p[:1], 1.2)[0], 1.)
        t = SimpleNamespace(info=dict(source=dict(kind='contour-sketch/1')))
        doc = dict(road_texture_width_m=5.5, far_away=dict(preset='imperial_360'))
        self.assertEqual(joined_width(t, doc), 5.5)
        for change in [dict(pavement=True), dict(road_texture_width_m=None), dict(far_away=None)]:
            self.assertFalse(joined_width(t, dict(doc, **change)))
        self.assertFalse(joined_width(SimpleNamespace(info={}), doc))
        self.assertEqual(writers(joined_gravel=True), dict(writers(), joined_gravel=1))
        self.assertEqual(writers(sketch_hills=True), dict(writers(), sketch_hills=2))

    def test_joined_mask_survives_the_native_gravel_mapper(self):
        from continuous_ground import gravel_phase, _section
        from gravel_surface import _bend_wear, _map, _join, stations
        t, road, ground, faces = sample()
        lane = _section(road, np.array([[i, i+1, i+7] for i in range(len(road)-7) if i % 7 < 6]
                                       + [[i+1, i+8, i+7] for i in range(len(road)-7) if i % 7 < 6]))
        normals, _ = shared_normals(road, ground)
        for width in (.5, 5.5, 12.):
            _, uv = _profile(t, road, ground['position'], width)
            phase = gravel_phase(t.road, ground['position']/100-ORIGIN, width)
            layers = list(_layers(road, ground, faces, normals, phase, uv, joined=True))
            self.assertEqual(layers[0][0], 'trim')
            strip = layers[0][1]
            along = stations([lane, strip])
            surface = [_map(lane, True, along[0]), _map(strip, False, along[1], joined=True)]
            _join(surface)
            bends = _bend_wear(lane, along[0])
            _join([_map(lane, True, along[0], wear=True, bends=bends),
                   _map(strip, False, along[1], joined=True, wear=True, bends=bends)])
            a = attrs(strip)[arrays(strip)[1]]
            b = attrs(surface[1])[arrays(surface[1])[1]]
            np.testing.assert_array_equal(a['position'], b['position'])
            np.testing.assert_array_equal(a['uv'][..., 0], b['uv'][..., 0])

    def test_pocket_reuses_rim_and_partitions_visual_faces(self):
        from continuous_ground import pocket_section
        t, road, ground, faces = sample()
        normals, _ = shared_normals(road, ground)
        alpha, uv = _profile(t, road, ground['position'], 5.5)
        parts = [None]+[s for _, s, _ in _layers(road, ground, faces, normals, alpha, uv)]
        verge = attrs(parts[1])
        xyz = np.vstack([verge['position'][0], verge['position'][1],
                         verge['position'][2:5]+[100., 600., 0.]])
        indices = np.array([[0, 1, 2], [2, 1, 3], [2, 3, 4]])
        n = np.tile([0., 0., 1.], (len(xyz), 1))
        phase = np.array([0., 0., 1., 1., 1.])
        section, vertices, triangles, rest = pocket_section(parts, xyz, indices, n, phase)
        np.testing.assert_array_equal(vertices[triangles], xyz[indices[~rest]])
        np.testing.assert_array_equal(arrays(section)[1], triangles[:, [0, 2, 1]])
        np.testing.assert_array_equal(rest, [False, False, True])
        mapped = attrs(section)
        np.testing.assert_array_equal(mapped['uv'][:2], verge['uv'][:2])
        np.testing.assert_array_equal(mapped['uv'][2:, 0], 1.)
        self.assertIsNone(pocket_section(parts, xyz, indices, n, np.ones(len(xyz))))

    def test_forest_gravel_uses_each_sides_grade_in_the_final_material(self):
        from gravel_surface import _map

        track, road, ground, faces = sample()
        alpha, uv = _profile(track, road, ground['position'], 5.5, 1.8)
        normal, _ = shared_normals(road, ground)
        bands = {name: data for name, data, _ in _layers(road, ground, faces, normal, alpha, uv)}
        marks = np.array([0., 100.])
        banks = (marks, np.array([[1., -1.], [1., -1.]]))
        for name in ('road', 'trim'):
            raw = bands[name]
            src = attrs(raw)['uv']
            d = np.round(src[:, 1]*3.6, 6)
            regular = attrs(_map(raw, False, d, forest=True, trim=name == 'trim'))
            result = attrs(_map(raw, False, d, forest=True, banks=banks, trim=name == 'trim'))
            np.testing.assert_array_equal(result['position'], regular['position'])
            delta = result['uv'][:, 0] - regular['uv'][:, 0]
            if name == 'road':
                self.assertTrue((delta[src[:, 2] < .5] < -.02).any())
                self.assertTrue((delta[src[:, 2] > .5] > .02).any())
            else:
                np.testing.assert_array_equal(result['uv'][src[:, 0] == 1., 0], 1.)

    def test_steep_welsh_cut_material_keeps_every_original_triangle(self):
        from forest_cuttings import exposure
        from test_desert_folds import bank

        _, core, _, _ = sample()
        for side in (-1, 1):
            p, f, _, _, lane = bank(grade=1.65, ridge=0., side=side)
            n = np.tile([0., -side*1.65, 1.], (len(p), 1))
            n /= np.linalg.norm(n, axis=1)[:, None]
            soil = (abs(p[f, 1]) > 3.).all(axis=1)
            weight = exposure(p, n, f[soil], lane.reshape(-1, 3))
            self.assertTrue((weight[abs(p[:, 1]) == 15.] > 0.).any())
            self.assertFalse(weight[np.isin(p[:, 0], [0., 48.])].any())
            self.assertFalse(weight[abs(p[:, 1]) >= 26.].any())
            self.assertTrue((weight >= 0.).all() and weight.max() <= .79)
            for xyz, normals in ((p, -n), (p, np.tile([0., 0., 1.], (len(p), 1))),
                                 (p-[0., 0., 60.], n), (p+[0., 90., 0.], n)):
                self.assertFalse(exposure(xyz, normals, f, lane.reshape(-1, 3)).any())
            road = core[:1].repeat(lane.size//3)
            road['position'] = lane.reshape(-1, 3)*100.
            data = core[:1].repeat(len(p))
            data['position'] = p*100.
            alpha = (abs(p[:, 1]) > 3.).astype(float)
            uv = np.zeros((len(p), 8))
            layers = list(_layers(road, data, f, n, alpha, uv, cuttings=True))
            self.assertEqual([key for key, _, _ in layers], ['trim', 'soil', 'cut'])
            np.testing.assert_array_equal(sum(mask.astype(int) for _, _, mask in layers), 1)
            for name, section, mask in layers:
                xyz, faces, _ = arrays(section)
                np.testing.assert_array_equal(xyz[faces], data['position'][f[mask]])
                if name == 'cut':
                    drawn = attrs(section)
                    self.assertTrue(np.isfinite(drawn['uv'].astype('<f2')).all())
                    np.testing.assert_allclose(drawn['uv'][faces, 0], 1.-weight[f[mask]])
                    np.testing.assert_allclose(drawn['normal'][faces], n[f[mask]])
            # Every cut triangle bordering unmodified soil must reach full turf.
            common = np.intersect1d(f[layers[-2][-1]], f[layers[-1][-1]])
            self.assertTrue(len(common))
            np.testing.assert_array_equal(weight[common], 0.)

            # The same stroke crosses some exposed and some normal soil.
            from cook import terrain_labels
            x, y, _ = p[common[np.argmax(abs(p[common, 1]))]]
            brush = [dict(x=x, y=y, radius=3.5)]
            painted = terrain_labels(data['position'], f, np.eye(3), np.zeros(3), brush) >= 0
            for _, _, selection in layers[-2:]:
                self.assertTrue((painted & selection).any())
            layers = list(_layers(road, data, f, n, alpha, uv, cuttings=True, painted=painted))
            _, section, ordinary = next(row for row in layers if row[0] == 'soil')
            self.assertTrue(ordinary[painted].all())
            kept = attrs(section)[arrays(section)[1][painted[ordinary]]]
            np.testing.assert_allclose(kept['uv'], terrain_uv(kept['position'].reshape(-1, 3)).reshape(-1, 3, 4))
            np.testing.assert_array_equal(kept['color'], road['color'][0])

    def test_elatia_blend_at_custom_widths(self):
        from continuous_ground import _section
        from gravel_surface import _bend_wear, _map, _join, stations
        t, road, ground, faces = sample()
        lane = _section(road, np.array([[i, i+1, i+7] for i in range(len(road)-7) if i % 7 < 6]
                                       + [[i+1, i+8, i+7] for i in range(len(road)-7) if i % 7 < 6]))
        normals, _ = shared_normals(road, ground)
        for width in (None, 0., .5, 5.5, 12.):
            with self.subTest(width=width):
                alpha, uv = _profile(t, road, ground['position'], width)
                parts = [lane] + [b for name, b, _ in _layers(road, ground, faces, normals, alpha, uv)
                                  if name != 'soil']
                d = stations(parts)
                mapped = [_map(part, i == 0, d[i], trim=i == len(parts)-1) for i, part in enumerate(parts)]
                _join(mapped)
                bends = _bend_wear(lane, d[0])
                _join([_map(part, i == 0, d[i], trim=i == len(parts)-1, wear=True, bends=bends)
                       for i, part in enumerate(parts)])
                orig = attrs(parts[-1])[arrays(parts[-1])[1]]['uv'][..., 0]
                edge = attrs(mapped[-1])[arrays(mapped[-1])[1]]['uv'][..., 0]
                self.assertTrue(np.all(edge[orig == 1.] == 1.))
                self.assertEqual(len(mapped), 3 if width in (5.5, 12.) else 2)

    def test_whole_faces_and_matching_shared_vertices_at_all_widths(self):
        t, road, ground, faces = sample()
        protected = road.tobytes()
        normals, count = shared_normals(road, ground)
        self.assertEqual(count, len(t.points)*2)
        for width in (None, 0., .5, 5.5, 12.):
            with self.subTest(width=width):
                alpha, uv = _profile(t, road, ground['position'], width)
                self.assertTrue(np.all((alpha >= 0.) & (alpha <= 1.)))
                layers = list(_layers(road, ground, faces, normals, alpha, uv))
                np.testing.assert_array_equal(np.sum([m for _, _, m in layers], axis=0), 1)
                sections = {name: attrs(part) for name, part, _ in layers}
                for name, part, selected in layers:
                    vertices, indices, _ = arrays(part)
                    np.testing.assert_array_equal(vertices[indices], ground['position'][faces[selected]])
                    np.testing.assert_allclose(np.linalg.norm(sections[name]['normal'], axis=1), 1)
                self.assertIn('trim', sections)
                self.assertEqual('road' in sections, width in (5.5, 12.))
                inner = sections.get('road', sections['trim'])
                join, ix = cKDTree(inner['position']).query(road.reshape(-1, 7)[:, [0, 6]]['position'])
                np.testing.assert_allclose(join, 0., atol=1.e-8)
                edge = road.reshape(-1, 7)[:, [0, 6]]
                np.testing.assert_array_equal(inner['normal'][ix], edge['normal'])
                np.testing.assert_array_equal(inner['uv'][ix, 1:], edge['uv'][:, :, 1:])
                if 'road' in sections:
                    np.testing.assert_array_equal(inner['uv'][ix], edge['uv'])
                for name, expected in [('road', 0.), ('soil', 1.)]:
                    if name not in sections:
                        continue
                    trim, other = sections['trim'], sections[name]
                    d, ids = cKDTree(other['position']).query(trim['position'])
                    hit = d < 1.e-6
                    self.assertTrue(hit.any())
                    np.testing.assert_array_equal(trim['uv'][hit, 0], expected)
                    np.testing.assert_allclose(trim['normal'][hit], other['normal'][ids[hit]], atol=1e-14)
                    if name == 'road':
                        np.testing.assert_array_equal(trim['uv'][hit, 1:], other['uv'][ids[hit], 1:])
                    else:
                        np.testing.assert_array_equal(other['uv'].reshape(-1, 2, 2), terrain_uv(other['position']))
                self.assertEqual(protected, road.tobytes())

    def test_ramp_reaches_soil_on_narrow_verges_and_unmapped_exterior(self):
        t, road, ground, _ = sample()
        widths = []
        for side in ('left', 'right'):
            rows = np.asarray(t.road['terrain'][side+'-verge']['vertices']).reshape(len(t.points), -1, 3)
            rim = rows[:, 0 if side == 'left' else -1]
            edge = road.reshape(-1, 7)[:, 0 if side == 'left' else -1]['position']
            world = (rim + ORIGIN)*100
            widths.extend(np.linalg.norm((world-edge)[:, :2], axis=1) / 100)
            phase, _ = _profile(t, road, np.vstack((world, [1.e6, 0., 0.])), 12.)
            np.testing.assert_array_equal(phase, 1.)
        self.assertLess(min(widths), 12.)
        a, _ = _profile(t, road, ground['position'], None)
        b, _ = _profile(t, road, ground['position'], 0.)
        np.testing.assert_array_equal(a, b)

    def test_control_pages_have_independent_channels_and_wrapped_gutters(self):
        from PIL import Image
        masks = control_maps()
        self.assertFalse(np.asarray(masks['M1'])[..., 3].any())
        for key, img in masks.items():
            normal = key == 'N'
            data = _pages(img, normal)
            self.assertEqual(len(data), 4 + MIPS*PAGE_BYTES)
            self.assertEqual(data, _pages(control_maps()[key], normal))
            page = data[4:4+PAGE_BYTES]
            a = np.asarray(Image.frombytes('RGB' if normal else 'RGBA', (136, 136), page,
                                             'bcn', (5, 'BC5') if normal else (3, 'DXT5')))
            np.testing.assert_array_equal(a[:, :4], a[:, 128:132])
            np.testing.assert_array_equal(a[-4:], a[4:8])
            if not normal:
                self.assertGreater(np.ptp(a[..., 0]), 20)

    def test_survey_option_and_legacy_ids(self):
        from unittest.mock import patch
        from automation import dispatch
        from far_away import validate_config
        from horizon import apply, uses_dunes
        options = dispatch('far_away.presets', {})['surrounds']
        self.assertEqual(options, {'elatia_360': {'label': 'Desert Dunes Fill'},
                                   'imperial_360': {'label': 'Imperial Dunes (LiDAR)'},
                                   'forest_360': {'label': 'Welsh Forest 360°'}})
        with patch('continuous_ground.surround') as append:
            for preset in (GREECE_PRESET, 'wales_360', 'loutraki_360', 'continuous_dunes'):
                config = {'preset': preset}
                validate_config(config)
                self.assertTrue(uses_dunes(config))
                apply(b'cell', 'route', config, print, ground_material='soil')
                append.assert_called_once_with(b'cell', 'route', print, 'soil', variation=0, gravel=None, on_sand=None)
                append.reset_mock()
                self.assertEqual(config, {'preset': preset})
            apply(b'cell', 'route', dict(preset=GREECE_PRESET, variation=5), print, ground_material='soil', on_sand=print)
            append.assert_called_once_with(b'cell', 'route', print, 'soil', variation=5, gravel=None, on_sand=print)
            append.reset_mock()
            self.assertEqual(apply(b'cell', 'route', None, print), (b'cell', None))
            self.assertFalse(uses_dunes({'preset': 'future_forest'}))
            append.assert_not_called()

    def test_imperial_survey_is_opt_in_and_verified(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from automation import dispatch
        from far_away import validate_config
        from imperial_dunes import survey
        validate_config({'preset': 'imperial_360'})
        with TemporaryDirectory() as folder, patch('urllib.request.urlopen') as fetch:
            path = Path(folder)/'local.tif'
            with patch('imperial_dunes.cache', return_value=path):
                with self.assertRaisesRegex(ValueError, 'Get the Imperial'):
                    survey()
                path.write_bytes(b'incomplete survey')
                with self.assertRaisesRegex(ValueError, 'verification failed'):
                    survey()
                with self.assertRaisesRegex(ValueError, 'fixed source'):
                    dispatch('far_away.prepare_imperial', {'url': 'unexpected'})
            fetch.assert_not_called()

    def test_imperial_rim_keeps_real_holes(self):
        from unittest.mock import patch
        from imperial_dunes import survey_rim
        points = np.arange(21.).reshape(7, 3)
        edges = np.array([[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 4]])
        with patch('imperial_dunes._rim', return_value=(points, edges)), patch(
                'imperial_dunes._internal_seam', side_effect=[True, True, False]):
            np.testing.assert_array_equal(survey_rim({})[1], edges)
        with patch('imperial_dunes._rim', return_value=(points, edges)), patch(
                'imperial_dunes._internal_seam', return_value=True):
            rim, boundary = survey_rim({})
            np.testing.assert_array_equal(rim, points[:4])
            np.testing.assert_array_equal(boundary, edges[:4])

    def test_imperial_crops_join_on_both_axes_and_at_corners(self):
        from imperial_dunes import sample
        ramp = np.arange(3420, dtype='f')
        for axis in (0, 1):
            level = np.broadcast_to(ramp, (3420, 3420))
            for x in (-5600., -1120., 1120., 3360.):
                xy = np.array([[x, 0], [0, x], [x, x], [x, -x]])
                def height(delta):
                    return sample([level if axis else level.T], xy+delta, np.ones(len(xy)))
                np.testing.assert_allclose(height(-1.e-5), height(1.e-5), atol=.002, rtol=0)

    def test_imperial_joins_every_edge_without_moving_the_rim(self):
        from unittest.mock import patch
        from horizon import _rim
        from imperial_dunes import terrain
        track, *_ = sample()
        rim, _ = _rim(track.road)
        level = np.broadcast_to(69., (3420, 3420))
        with patch('imperial_dunes.survey', return_value=[level]):
            points, faces, normals, report = terrain(
                track, rim_normals=lambda v: np.tile([0., 0., 1.], (len(v), 1)), preview=True)
        np.testing.assert_array_equal(points[:len(rim)], rim)
        np.testing.assert_allclose(normals[:len(rim), 2], 1)
        self.assertEqual(report['open_survey_edges'], 0)
        self.assertEqual(report['triangles'], len(faces))
        self.assertFalse(report['collision'])
        self.assertGreaterEqual(report['minimum_extent_m'], 2500)

    def test_midpoints_and_split_edges_start_at_the_same_texture_column(self):
        from sand_transition import sand_uv, FADE_M
        rim = np.array([[0., 0., 0.], [25., 0., 1.], [25., 10., 2.], [0., 10., 2.]])
        edges = np.array([[0, 1], [1, 2], [2, 3], [3, 0]])
        x = np.arange(0., 25.01, .25)
        bank = np.c_[x, 0*x, x/25.]
        points = np.vstack([bank, bank-[0., 1., 0.]])
        uv, phase = sand_uv(rim, points, None, rim[:2], edges=edges)
        np.testing.assert_array_equal(uv[:len(x), 0, 0], .0625)
        np.testing.assert_allclose(phase[len(x):], 1./FADE_M)

    def test_bank_starts_at_survey_grade_and_rejoins_the_fill(self):
        from imperial_dunes import continue_bank, cKDTree
        rim = np.array([[0., 0., 2., 0., -.25, 1.], [2., 0., 2., 0., -.25, 1.]])
        xy = np.array([[1., d] for d in (0., .001, 11., 20.)])
        z = np.full(4, 7.)
        continue_bank(rim, np.array([[0, 1]]), xy, z, cKDTree(rim[:, :2]))
        self.assertEqual(z[0], 2.)
        self.assertAlmostEqual((z[1]-z[0])/.001, .25, places=3)
        np.testing.assert_array_equal(z[2:], 7.)

    def test_steep_sand_keeps_its_aspect_and_eases_into_distant_light(self):
        from imperial_dunes import sand_normals, unit
        n = unit(np.tile([.3, -.4, 1.], (5, 1)))
        lit = sand_normals(n, np.array([0., 40., 120., 220., 500.]))
        np.testing.assert_allclose(lit[0], n[0])
        np.testing.assert_allclose(np.linalg.norm(lit, axis=1), 1.)
        np.testing.assert_allclose(lit[:, 0]/lit[:, 1], -.75)
        grade = np.linalg.norm(lit[:, :2], axis=1)/lit[:, 2]
        self.assertTrue((np.diff(grade) <= 0).all())
        self.assertLess(grade[-1], .13)

    def test_one_sand_surface_has_a_uniform_tail_and_no_ridge_boundary(self):
        from sand_transition import sand_maps, sand_uv, GOLD, FADE_M, DETAIL_M
        rim = np.array([[0., 0., 0.]])
        d = np.array([0., 10., 20., FADE_M, 63., 64., 65., DETAIL_M-1., DETAIL_M, 2500.])
        xyz = np.column_stack([d, d*0, d*0])
        up = np.tile([0., 0., 1.], (len(d), 1))
        uv, phase = sand_uv(rim, xyz, up, xyz)
        self.assertEqual(phase[0], 0.)
        self.assertTrue((np.diff(phase) >= 0).all())
        self.assertTrue((phase[d >= FADE_M] == 1).all())
        self.assertTrue((np.diff(uv[:, 0, 0]) >= 0).all())
        np.testing.assert_array_equal(uv[:, 0, 0] == .875, d >= DETAIL_M)
        self.assertEqual(uv[0, 0, 0], .0625)
        self.assertEqual(uv[3, 0, 0], .3125)
        np.testing.assert_array_equal(uv[:, 0], uv[:, 1])
        maps, repeat = sand_maps(512), sand_maps(512)
        for name, channel, tail in [('BaseColor', 0, GOLD), ('Normal', 0, [128, 128, 255]),
                                    ('Packed', 1, [255, 242, 0])]:
            texture = np.asarray(maps[name])
            self.assertTrue((texture[:, 448:] == tail).all())
            if name == 'Packed':
                self.assertTrue((texture == tail).all())
            else:
                self.assertGreater(texture[:, 200:352, channel].std(), 3.)
            np.testing.assert_array_equal(texture, np.asarray(repeat[name]))
        self.assertGreater(np.asarray(maps['BaseColor'])[:, 32, 0].std(), 5.)
        # The coarse verge continues into the fill and loses relief before
        # the dune ripples become dominant.
        relief = np.asarray(maps['Normal'])[:, :, :2].astype(float)
        self.assertGreater(relief[:, 32].std(), 2*relief[:, 96].std())

    def test_grain_stays_resolved_on_a_long_diagonal_and_both_caps(self):
        from sand_transition import grain_v, GRAIN_M
        tangent = np.array([.8, -.6])
        side = np.array([.6, .8])
        line = np.arange(0., 15001., 2.)[:, None]*tangent
        xy = line[-1]+np.arange(-20., 0., .1)[:, None]*tangent+12*side
        v = grain_v(line, xy).astype('f2')
        self.assertTrue(((0 <= v) & (v <= 1)).all())
        self.assertGreater(np.count_nonzero(np.diff(v)), 195)
        for end in (line[0]-10*tangent, line[-1]+10*tangent):
            cap = grain_v(line, end+np.arange(9)[:, None]*side).astype('f2')
            # Compare physical distance after UV quantization on both caps.
            self.assertEqual(len(np.unique(cap)), 9)
            self.assertAlmostEqual(float(np.ptp(cap))*GRAIN_M, 4.23, delta=.07)

    def test_isolate_only_the_two_template_sky_probe_heights(self):
        import struct
        from sand_transition import _shift_probes, PROBE_HEIGHTS, SKY_PROBES

        paths = {-7: '/Game/Levels/WalesS4HafrenSouthBakedOcclusionTextures/T_IndirectionTexture_M',
                 -8: '/Game/Levels/WalesS4HafrenSouthBakedOcclusionTextures/T_ProbeColumnsHeightAtlas_M'}
        for name, (start, refs) in SKY_PROBES.items():
            grid = struct.pack('<8i6d', 2, 8, 8, 4, 8, 8, 4, 2, 1400., 1400., 4000., 5600., 5600., 4000.)
            head = bytes(start) + grid
            tail = bytes(refs) + struct.pack('<ii', -7, -8)
            head += tail
            tail = b'end'
            raw = head + struct.pack('<2d', *PROBE_HEIGHTS) + tail
            shifted = _shift_probes(raw, name, paths.get)
            expected = list(PROBE_HEIGHTS)
            for k in (0, 1):
                expected[k] -= 1_000_000.
            self.assertEqual(shifted, head + struct.pack('<2d', *expected) + tail)
            self.assertEqual(_shift_probes(shifted, name, paths.get), shifted)
            for bad in (raw[:start], head + bytes(16) + tail, raw[:-9]):
                with self.assertRaises(ValueError):
                    _shift_probes(bad, name, paths.get)
            with self.assertRaises(ValueError):
                _shift_probes(raw, name, lambda _: 'other')

    def test_hollow_preserves_rim_and_distant_faces(self):
        from sand_transition import ease_hollow
        steep = np.array([.8, 0., .6])
        old = np.array([steep, steep, steep, steep, [0., 0., 1.]])
        lit = ease_hollow(old, np.array([0., 10., 42., 105., 20.]))
        np.testing.assert_array_equal(lit[[0, 3, 4]], old[[0, 3, 4]])
        np.testing.assert_allclose(np.linalg.norm(lit, axis=1), 1.)
        self.assertTrue(np.all(lit[1:3, 0] / lit[1:3, 2] <= .105))
        self.assertTrue(np.all(lit[1:3, 0] > 0.))


    def test_only_a_verified_imperial_join_can_be_reused_for_scenery(self):
        from continuous_ground import STYLE
        from incremental_paint import _has_continuous_dunes
        from imperial_dunes import SHA, SCALE
        from sand_transition import DETAIL_M
        horizon = dict(preset='imperial_360', near_material='soil', material='sand',
                       source_sha256=SHA, open_survey_edges=0,
                       dune_scale=SCALE, wind_ripples=True, detail_fade_m=DETAIL_M,
                       continuous_sand=True, sand_lighting=2, precomputed_sun_shadows=False)
        audit = dict(ground_style=dict(style=STYLE, material='soil'), horizon=horizon)
        self.assertTrue(_has_continuous_dunes(audit))
        for key in horizon:
            incomplete = horizon.copy()
            del incomplete[key]
            self.assertFalse(_has_continuous_dunes(dict(audit, horizon=incomplete)))

    def test_changed_saved_setting_still_needs_a_full_build(self):
        from incremental_paint import edit_plan
        previous = dict(added=[], far_away={'preset': 'elatia_360'})
        with self.assertRaisesRegex(ValueError, 'settings'):
            edit_plan(previous, dict(previous, far_away=None), [])

    def test_install_rejects_superseded_gravel_even_with_incremental_parent(self):
        from contextlib import nullcontext
        from unittest.mock import patch
        import workflow
        job = dict(stage='lidar-123456789abc', status='ready', plan={'plan_id':'approved'},
                   ground_style='greece-gravel-v1', incremental_paint=True)
        with (patch.object(workflow, 'locked', return_value=nullcontext()),
              patch.object(workflow, 'status', return_value=job),
              patch.object(workflow, '_idle'), patch.object(workflow, 'emit'),
              patch.object(workflow, '_incremental_ground_ready', return_value=True),
              patch.object(workflow, 'spawn') as spawn):
            with self.assertRaisesRegex(ValueError, 'Build this draft again'):
                workflow.install('job', 'approved')
            spawn.assert_not_called()
            from new_stage_cook import writers
            job['writers'] = writers()
            with self.assertRaisesRegex(ValueError, 'updated ground materials'):
                workflow.install('job', 'approved')
            job['ground_style'] = 'continuous-dirt-v1'
            with self.assertRaisesRegex(ValueError, 'exact displayed'):
                workflow.install('job', 'other')
            workflow.install('job', 'approved')
            spawn.assert_called_once_with('job', 'install')


if __name__ == '__main__':
    unittest.main()
