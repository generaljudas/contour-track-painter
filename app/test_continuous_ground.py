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


class ContinuousGroundTests(unittest.TestCase):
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

    def test_one_dune_choice_and_all_saved_ids_use_the_same_soil(self):
        from unittest.mock import patch
        from automation import dispatch
        from far_away import validate_config
        from horizon import apply, uses_dunes
        options = dispatch('far_away.presets', {})['surrounds']
        self.assertEqual(options, {'elatia_360': {'label': 'Desert Dunes Fill'}})
        with patch('continuous_ground.surround') as append:
            for preset in (GREECE_PRESET, 'wales_360', 'loutraki_360', 'continuous_dunes'):
                config = {'preset': preset}
                validate_config(config)
                self.assertTrue(uses_dunes(config))
                apply(b'cell', 'route', config, print, ground_material='soil')
                append.assert_called_once_with(b'cell', 'route', print, 'soil', variation=0, soft=False)
                append.reset_mock()
                self.assertEqual(config, {'preset': preset})
            apply(b'cell', 'route', dict(preset=GREECE_PRESET, variation=5), print, ground_material='soil')
            append.assert_called_once_with(b'cell', 'route', print, 'soil', variation=5, soft=False)
            append.reset_mock()
            self.assertEqual(apply(b'cell', 'route', None, print), (b'cell', None))
            self.assertFalse(uses_dunes({'preset': 'future_forest'}))
            append.assert_not_called()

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
