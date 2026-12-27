"""Synthetic pavement checks. No installed game, artwork or draft needed."""
from types import SimpleNamespace
import unittest

import numpy as np
from scipy.spatial import cKDTree

import project  # Load the portable engine paths first.
from cook import arrays
from elatia_road_shoulder import attrs
from forest_pavement import _sections, apply
from gravel_uv import local_section
from lidar_scene import build_scene
from procmesh import make_sections, ORIGIN, write_section


def _survey():
    x = np.arange(321)*.8
    y = 4.*np.sin(x*.058)
    offsets = np.arange(-12., 13.)
    centre = np.column_stack((x, y, .06*x))
    heights = centre[:, 2, None] + np.maximum(np.abs(offsets)-2, 0.)**1.2*.09
    sample = dict(center=centre, offsets=offsets, heights=heights,
                  widths=4.55+.95*np.sin(.173*x), surface='asphalt')
    road, _ = build_scene(sample, decorate=False)
    track = SimpleNamespace(road=road, station=np.asarray(road['station']), fit=dict(origin_ue_m=ORIGIN))
    parts = [write_section(v, f, name == 'road', 7)
             for name, v, f in make_sections(dict(road, mesh=road['driving_mesh']), [])]
    return track, parts


class PavementTests(unittest.TestCase):
    def setUp(self):
        self.track, self.parts = _survey()

    def test_lane_and_shoulder_retain_all_original_triangle_corners(self):
        sections, splits, counts, welded = _sections(self.parts, self.track)
        self.assertEqual(len(sections), 3)
        self.assertEqual(welded, 2*len(self.track.station))
        self.assertTrue(all(n > 0 for n in splits))
        self.assertEqual(sum(counts.values()), sum(len(arrays(p)[1]) for p in self.parts[1:]))
        for a, b in zip(self.parts[:2], sections[:2], strict=True):
            old, faces, _ = arrays(a)
            new, tris, _ = arrays(b)
            np.testing.assert_array_equal(old[faces], new[tris])
        source, lane, soil = map(attrs, (self.parts[0], sections[0], sections[-1]))
        self.assertTrue(np.all(soil['color'] == source['color'][0]))
        self.assertAlmostEqual(np.ptp(lane['uv'][:, 0]), 1.)
        self.assertAlmostEqual(np.ptp(lane['uv'][:, 2]), .4937)
        for part in sections[:2]:
            v, faces, _ = arrays(part)
            uv = attrs(part)['uv']
            self.assertTrue(np.all(np.isfinite(uv)))
            self.assertLess(np.max(abs(uv[:, 1])), 51)
            self.assertLess(np.max(abs(uv[:, 7])), 5)
            self.assertTrue(np.all(np.ptp(uv[faces, 1].astype('f2'), axis=1) > 0))
        faces = arrays(sections[0])[1]
        pairs = lane['uv'][faces].reshape(len(faces), 3, 4, 2)
        delta = np.diff(pairs, axis=1).transpose(0, 2, 1, 3)
        self.assertTrue(np.all(abs(np.linalg.det(delta)) > 1.e-10))

    def test_wet_mask_and_trim_phases_at_both_ends_of_a_precision_split(self):
        sections = _sections(self.parts, self.track)[0]
        for section in sections[:2]:
            records = attrs(section)
            xyz = records['position']
            _, first, group = np.unique(xyz, axis=0, return_index=True, return_inverse=True)
            nearest = first[group.ravel()]
            duplicates = nearest != np.arange(len(records))
            self.assertTrue(duplicates.any())
            uv = records['uv'][:, 1::2].astype('<f2').astype(float)
            shift = abs(uv[duplicates]-uv[nearest[duplicates]])
            np.testing.assert_array_equal(shift, np.broadcast_to([100., 50., 4., 0.], shift.shape))
            for scale in (.04, .2, 1.3):
                turns = shift[:, :2]*scale
                np.testing.assert_allclose(turns, np.rint(turns), atol=1.e-8)
            self.assertLessEqual(np.max(abs(uv[:, 0]-records['uv'][:, 1]))*4, .0625)

    def test_shared_normals_and_phase_at_lane_and_soil(self):
        sections, _, _, _ = _sections(self.parts, self.track)
        n = len(self.track.station)
        for index in (0, 1):
            inside, outside = map(attrs, sections[index:index+2])
            d, near = cKDTree(inside['position']).query(outside['position'])
            mask = d < .001
            self.assertGreaterEqual(mask.sum(), n*2)
            a, b = inside[near[mask]], outside[mask]
            if index:
                np.testing.assert_allclose(a['normal'], b['normal'], atol=1.e-10, rtol=0)
                np.testing.assert_allclose(a['uv'][:, 0], 1., atol=1.e-10)
                alpha = a['color'] >> 24
                self.assertTrue(np.all((alpha >= 214) & (alpha <= 250)))
                self.assertTrue(np.all((a['color'] & 0xffffff) == 0))
                continue
            for key in ('color', 'normal', 'tangent'):
                np.testing.assert_allclose(a[key], b[key], atol=1.e-10, rtol=0)
            np.testing.assert_allclose(b['uv'][:, 0], 0., atol=1.e-10)
            delta = a['uv']-b['uv']
            np.testing.assert_allclose(delta, np.rint(delta), atol=1.e-10)
            np.testing.assert_allclose(delta[:, 7], 0., atol=1.e-10)

    def test_gravel_default_still_wraps_all_four_periodic_v_coordinates(self):
        part = self.parts[0]
        original, _ = local_section(part)
        explicit, _ = local_section(part, shift_last=True)
        self.assertEqual(original, explicit)
        unwrapped, _ = local_section(part, shift_last=False)
        a, b = attrs(original), attrs(unwrapped)
        np.testing.assert_array_equal(a['uv'][:, :7], b['uv'][:, :7])
        self.assertGreater(np.max(abs(a['uv'][:, 7]-b['uv'][:, 7])), .5)
        np.testing.assert_array_equal(attrs(part)['uv'][arrays(part)[1], 7],
                                      b['uv'][arrays(unwrapped)[1], 7])

    def test_end_caps_keep_planar_soil_without_extending_asphalt(self):
        sections, _, counts, _ = _sections(self.parts, self.track)
        a = attrs(self.parts[1])['position'][0]
        b = attrs(self.parts[2])['position'][4]
        c = a + np.array([-150., 0., 0.])
        cap = write_section(np.stack((a, b, c)), np.array([[0, 1, 2]]))
        extended, _, report, _ = _sections([*self.parts, cap], self.track)
        self.assertEqual(report['soil'], counts['soil']+1)
        self.assertEqual(report['shoulder'], counts['shoulder'])
        for original, updated in zip(sections[:2], extended[:2], strict=True):
            pos, faces, _ = arrays(original)
            after, tris, _ = arrays(updated)
            np.testing.assert_array_equal(after[tris], pos[faces])

    def test_terrain_and_edge_masks_target_the_munster_grass_layers(self):
        from forest_pavement import _grass
        maps = _grass()
        a, b = (np.asarray(maps[k]) for k in ('M1', 'M2'))
        self.assertTrue(np.all(a == [0, 0, 255, 0]))
        self.assertTrue(np.all(b[..., (0, 3)] == 0))
        self.assertGreater(np.median(b[..., 1]), 185)
        self.assertGreater(np.ptp(b[..., 1]), 50)
        self.assertLessEqual(b[..., 2].max(), 85)

    def test_lidar_writer_and_visual_stage_agree_on_lane_material(self):
        from forest_pavement import LANE
        from lidar_native import ASPHALT
        self.assertEqual(LANE, ASPHALT)

    def test_invalid_stage_and_repeated_station_rejected_before_reading_game(self):
        self.track.road['surface'] = 'fine_gravel'
        with self.assertRaisesRegex(ValueError, 'Unsupported pavement'):
            apply(None, None, self.track, None)
        self.track.station[2] = self.track.station[1]
        with self.assertRaisesRegex(ValueError, 'strictly increasing'):
            _sections(self.parts, self.track)


if __name__ == '__main__':
    unittest.main()
