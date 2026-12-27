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


def _survey(*, cut=False):
    x = np.arange(321)*.8
    y = 4.*np.sin(x*.058)
    offsets = np.arange(-12., 13.)
    centre = np.column_stack((x, y, .06*x))
    heights = centre[:, 2, None] + np.maximum(np.abs(offsets)-2, 0.)**1.2*.09
    sample = dict(center=centre, offsets=offsets, heights=heights,
                  widths=4.55+.95*np.sin(.173*x), surface='asphalt')
    if cut:
        # A level lane with a 2:1 cut on the right and 1:1 drop on the left.
        # The banks steepen before the wet UV split and level out after it.
        strength = np.interp(x, [24., 72., 220., 238.], [0., 1., 1., 0.])
        profile = 2.*np.maximum(offsets-2., 0.) - np.maximum(-offsets-2., 0.)
        sample.update(center=np.column_stack((x, np.zeros((len(x), 2)))), widths=4.,
                      heights=strength[:, None]*profile)
    road, _ = build_scene(sample, decorate=False)
    track = SimpleNamespace(road=road, station=np.asarray(road['station']), fit=dict(origin_ue_m=ORIGIN))
    parts = [write_section(v, f, name == 'road', 7)
             for name, v, f in make_sections(dict(road, mesh=road['driving_mesh']), [])]
    return track, parts


class PavementTests(unittest.TestCase):
    def setUp(self):
        self.track, self.parts = _survey()

    def assert_same_surface(self, original, divided_parts):
        # A T-junction at a cap, diagonal, band or UV seam would leave an
        # unpaired edge. Compare all oriented boundary segments exactly.
        def topology(parts):
            xyz = np.vstack([arrays(p)[0][arrays(p)[1]] for p in parts])
            cross = np.cross(xyz[:, 1]-xyz[:, 0], xyz[:, 2]-xyz[:, 0])
            areas = np.linalg.norm(cross, axis=1)
            self.assertGreater(areas.min(), .001)
            points, group = np.unique(xyz.reshape(-1, 3), axis=0, return_inverse=True)
            ids = group.reshape(-1, 3)
            edges = np.stack([ids, np.roll(ids, -1, axis=1)], axis=-1).reshape(-1, 2)
            _, selected, n = np.unique(np.sort(edges, axis=1), axis=0, return_index=True, return_counts=True)
            self.assertEqual(n.max(), 2)
            border = points[edges[selected[n == 1]]]
            return border, areas.sum(), cross.sum(axis=0)
        before, area, projection = topology(original)
        after, divided, total = topology(divided_parts)
        np.testing.assert_array_equal(after, before)
        np.testing.assert_allclose(divided, area, rtol=1.e-10)
        np.testing.assert_allclose(total, projection, rtol=1.e-10, atol=1.e-6)

    def test_lane_and_ground_unchanged_and_shoulder_partition_watertight(self):
        sections, splits, counts, welded = _sections(self.parts, self.track)
        self.assertEqual(len(sections), 4)
        self.assertEqual(welded, 2*len(self.track.station))
        self.assertTrue(all(n > 0 for n in splits))
        self.assertEqual(counts['soil'], sum(len(arrays(p)[1]) for p in self.parts[2:]))
        old, faces, _ = arrays(self.parts[0])
        new, tris, _ = arrays(sections[0])
        np.testing.assert_array_equal(old[faces], new[tris])
        self.assert_same_surface(self.parts[1:2], sections[1:3])
        source, lane, soil = map(attrs, (self.parts[0], sections[0], sections[-1]))
        self.assertTrue(np.all(soil['color'] == source['color'][0]))
        self.assertAlmostEqual(np.ptp(lane['uv'][:, 0]), 1.)
        self.assertAlmostEqual(np.ptp(lane['uv'][:, 2]), .4937)
        for part in sections[:3]:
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
        self.assert_wet_phases(_sections(self.parts, self.track)[0])

    def assert_wet_phases(self, sections):
        for section in sections[:3]:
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

    def test_longitudinal_drift_leaves_wear_and_measured_bends_untouched(self):
        from unittest.mock import patch
        from forest_pavement import _texture_station
        s = np.arange(0., 40_000., .8)
        q = _texture_station(s)
        self.assertLessEqual(abs(q-s).max(), 3.1)
        self.assertLessEqual(abs(np.diff(q)/np.diff(s)-1.).max(), .0321)
        # Formerly the same wet pattern returned at all five D2566 splits.
        comparison = np.arange(200., 2000., 400.)
        self.assertGreater(abs(np.diff(_texture_station(comparison))-400.).min(), 3.)
        drift = _sections(self.parts, self.track)[0]
        with patch('forest_pavement._texture_station', side_effect=lambda station:station):
            fixed = _sections(self.parts, self.track)[0]
        for initial, varied in zip(fixed[:3], drift[:3], strict=True):
            a, b = attrs(initial)[arrays(initial)[1]], attrs(varied)[arrays(varied)[1]]
            for key in ('position', 'normal', 'tangent', 'color'):
                np.testing.assert_array_equal(a[key], b[key])
            np.testing.assert_array_equal(a['uv'][..., [0, 2, 4, 6, 7]], b['uv'][..., [0, 2, 4, 6, 7]])
            np.testing.assert_array_equal(b['uv'][..., 1], 2*b['uv'][..., 3])
            delta = b['uv'][..., 5]-a['uv'][..., 5]
            self.assertLessEqual(abs(delta-np.rint(delta)).max(), 1./512.)
            self.assertGreater(abs(b['uv'][..., 1]-a['uv'][..., 1]).max(), .1)

    def test_shared_normals_and_phase_at_lane_and_soil(self):
        self.assert_shared_edges(_sections(self.parts, self.track)[0], len(self.track.station))

    def assert_shared_edges(self, sections, n):
        for index in (0, 1, 2):
            inside, outside = map(attrs, sections[index:index+2])
            d, near = cKDTree(inside['position']).query(outside['position'])
            mask = d < .001
            self.assertGreaterEqual(mask.sum(), n*2)
            a, b = inside[near[mask]], outside[mask]
            if index == 2:
                np.testing.assert_allclose(a['normal'], b['normal'], atol=1.e-10, rtol=0)
                np.testing.assert_allclose(a['uv'][:, 0], 1., atol=1.e-10)
                alpha = a['color'] >> 24
                self.assertTrue(np.all((alpha >= 214) & (alpha <= 250)))
                self.assertTrue(np.all((a['color'] & 0xffffff) == 0))
                continue
            for key in ('color', 'normal', 'tangent'):
                np.testing.assert_allclose(a[key], b[key], atol=1.e-10, rtol=0)
            if index == 1:
                np.testing.assert_allclose(a['uv'][:, 0], .2, atol=1.e-10)
                np.testing.assert_allclose(b['uv'][:, 0], .2, atol=1.e-10)
            else:
                # Only the start and finish taper the strip to the lane.
                self.assertEqual((b['uv'][:, 0] > 0).sum(), 4)
            delta = a['uv'][:, 1:]-b['uv'][:, 1:]
            np.testing.assert_allclose(delta, np.rint(delta), atol=1.e-10)
            np.testing.assert_allclose(delta[:, 6], 0., atol=1.e-10)

    def test_trim_stops_at_the_foot_of_a_cut_and_soil_covers_the_rest(self):
        track, parts = _survey(cut=True)
        original = parts.copy()
        sections, _, counts, _ = _sections(parts, track)
        # The same cached geometry can still supply a gravel build.
        self.assertEqual(parts, original)
        lane, faces, _ = arrays(original[0])
        asphalt, tris, _ = arrays(sections[0])
        np.testing.assert_array_equal(lane[faces], asphalt[tris])
        self.assertGreater(counts['soil'], sum(len(arrays(p)[1]) for p in parts[2:]))
        self.assert_same_surface(parts[1:], sections[1:])
        self.assert_wet_phases(sections)
        self.assert_shared_edges(sections, len(track.station))

        # Test the final mesh in centimetres. The original shoulders
        # reached 180 cm above and 90 cm below the level lane.
        for section, height, width in ((sections[1], 5.16, 38.7), (sections[2], 12., 90.)):
            xyz = attrs(section)['position']-ORIGIN*100
            self.assertLessEqual(np.max(abs(xyz[:, 2])), height+1.e-7)
            flat = xyz[(xyz[:, 0] > 500.) & (xyz[:, 0] < 1500.)]
            self.assertAlmostEqual(np.max(abs(flat[:, 1]))-200., width)
            bank = xyz[(xyz[:, 0] > 8000.) & (xyz[:, 0] < 21000.)]
            np.testing.assert_allclose([bank[:, 2].min(), bank[:, 2].max()], [-height, height], atol=1.e-7)
        soil = attrs(sections[-1])
        xyz = soil['position']-ORIGIN*100
        bank = (xyz[:, 0] > 8000.) & (xyz[:, 0] < 21000.)
        # The soil reaches within 6 cm of the road on the uphill side
        # and 12 cm on the downhill side, with no strip of bare asphalt.
        for side, edge, slope in ((1, 206., 2.), (-1, 212., 1.)):
            here = bank & (xyz[:, 1]*side > 0)
            self.assertAlmostEqual(np.min(xyz[here, 1]*side), edge)
            # The bank should reflect light according to its own slope.
            contact = here & np.isclose(xyz[:, 1]*side, edge)
            np.testing.assert_allclose(soil['normal'][contact, 2], 1./np.hypot(1., slope))
        self.assertTrue(np.all(np.isfinite(soil['uv'])))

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
        for original, updated in zip(sections[:3], extended[:3], strict=True):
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

    def test_local_materials_reject_stock_names_and_unknown_builds_before_reading_assets(self):
        from forest_pavement import _materials
        game = SimpleNamespace(build='26756580')
        for name in ('AlsaceS2Munster', 'ContourLidar123456789abc/../Other', 'ContourLidar1'):
            with self.assertRaisesRegex(ValueError, 'local Contour survey'):
                _materials(game, name)
        with self.assertRaisesRegex(ValueError, 'supported build'):
            _materials(SimpleNamespace(build='other'), 'ContourLidar123456789abc')

    def test_invalid_stage_and_repeated_station_rejected_before_reading_game(self):
        self.track.road['surface'] = 'fine_gravel'
        with self.assertRaisesRegex(ValueError, 'Unsupported pavement'):
            apply(None, None, self.track, None)
        self.track.station[2] = self.track.station[1]
        with self.assertRaisesRegex(ValueError, 'strictly increasing'):
            _sections(self.parts, self.track)


if __name__ == '__main__':
    unittest.main()
