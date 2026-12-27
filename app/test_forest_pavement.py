"""Synthetic pavement checks. No installed game, artwork or draft needed."""
from types import SimpleNamespace
import unittest

import numpy as np
from scipy.spatial import cKDTree

import project  # Load the portable engine paths first.
from cook import arrays
from elatia_road_shoulder import attrs
from forest_pavement import _racing_line, _sections, apply
from gravel_uv import local_section
from lidar_scene import build_scene
from procmesh import make_sections, ORIGIN, write_section


def _survey(*, cut=False, dense=False, bends=False):
    x = np.arange(321)*.8
    if dense:
        x = np.r_[x[:220], 176.+np.arange(89)*.4]
    y = 4.*np.sin(x*.058)
    offsets = np.arange(-12., 13.)
    centre = np.column_stack((x, y, .06*x))
    heights = centre[:, 2, None] + np.maximum(np.abs(offsets)-2, 0.)**1.2*.09
    sample = dict(center=centre, offsets=offsets, heights=heights,
                  widths=4.55+.95*np.sin(.173*x), surface='asphalt')
    if bends:
        sample.update(center=np.column_stack((x, 6.*np.sin(.089*x), 0.*x)),
                      heights=np.zeros_like(heights), widths=5.1)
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

    def test_shoulder_projection_uses_adjacent_segments_on_both_legs_of_a_hairpin(self):
        from munster_cuts import _shoulder_projection

        centre = np.array([(0., 0.), (.4, 0.), (1.6, 0.), (4., 0.), (12., 0.),
                           (12., 8.), (4., 8.), (0., 8.)])
        s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(centre, axis=0), axis=1))]
        lane = np.zeros((len(s), 7, 3))
        lane[:, :, :2] = centre[:, None, :]
        lane[:, :, 1] += np.where(np.arange(len(s)) < 5, 1., -1.)[:, None]*np.arange(-3, 4)
        project_xy = _shoulder_projection(lane*100., s)
        # The first two queries share the nearest pair, one vertex on
        # each leg. For the last, both nearest vertices are behind it.
        xy = np.array([(4.6, 3.96), (4.6, 4.04), (.6, -2.)])
        along, offset = project_xy(xy)
        np.testing.assert_allclose(along, [4.6, 27.4, .6])
        np.testing.assert_allclose(offset, [3.96, 3.96, -2.])

    def test_worn_inside_cuts_keep_the_road_watertight(self):
        from munster_cuts import plan, weight

        track, parts = _survey(bends=True)
        cuts = plan(track)
        self.assertGreaterEqual(len(cuts.apex), 3)
        self.assertEqual(set(cuts.side), {-1, 0, 1})
        along, offset = cuts.station, cuts.offset
        np.testing.assert_allclose(weight(cuts, along, offset), cuts.strength)
        np.testing.assert_array_equal(weight(cuts, along, -offset), 0.)
        np.testing.assert_array_equal(weight(cuts, along, offset+1.), 0.)
        self.assertTrue((abs(offset[cuts.strength > .7]) > 2.).all())
        result, _, _, _ = _sections(parts, track)
        self.assert_same_surface(parts, result)
        self.assert_shared_edges(result, len(track.station))
        outer = result[2]
        v = attrs(outer)
        # The inner seam also inherits green from the existing lane.
        wear = (v['uv'][:, 0] > .2) & (((v['color'] >> 8) & 255) > 0)
        self.assertGreater(wear.sum(), 100)
        self.assertGreater(v['uv'][wear, 0].min(), .28)
        self.assertLess(v['uv'][wear, 0].min(), .55)
        self.assertLess(v['uv'][wear, 0].max(), 1.)
        wet = v['uv'][arrays(outer)[1], 1].astype('f2')
        self.assertGreater(np.ptp(wet, axis=1).min(), 0.)

    def test_repeated_passes_leave_two_grooves_and_unit_surface_frames(self):
        from munster_cuts import _passes, plan

        track, parts = _survey(bends=True)
        cuts = plan(track)
        for sign in (-1, 1):
            i = np.argmax(cuts.strength*(cuts.side == sign))
            at = cuts.station[i]
            x = np.linspace(-.6, .6, 601)
            mask, slope = _passes(cuts, np.full_like(x, at), cuts.offset[i]+sign*x)
            peaks = np.flatnonzero((mask[1:-1] > mask[:-2]) & (mask[1:-1] > mask[2:]))+1
            self.assertEqual(len(peaks), 2)
            self.assertLess(x[peaks[0]], -.05)
            self.assertGreater(x[peaks[1]], .05)
            self.assertGreater(np.ptp(slope), .1)
            np.testing.assert_array_equal(mask[[0, -1]], 0.)
        sections, _, _, _ = _sections(parts, track)
        rows = attrs(sections[2])
        for name in ('normal', 'tangent'):
            np.testing.assert_allclose(np.linalg.norm(rows[name], axis=1), 1., atol=1.e-6)
        np.testing.assert_allclose(np.sum(rows['normal']*rows['tangent'], axis=1), 0., atol=1.e-6)

    def test_no_cuts_on_steep_shoulders_or_missing_survey(self):
        from munster_cuts import plan, weight

        track, _ = _survey(bends=True)
        for i, name in enumerate(('left', 'right')):
            mesh = track.road['terrain'][name+'-shoulder']
            vertices = np.asarray(mesh['vertices']).reshape(-1, 2, 3)
            vertices[:, i, 2] += 1.
            mesh['vertices'] = vertices.reshape(-1, 3).tolist()
        for fixture in (track, self.track, SimpleNamespace()):
            cuts = plan(fixture)
            self.assertFalse(cuts.apex)
            np.testing.assert_array_equal(weight(cuts, [1., 2.], [1., 2.]), [0., 0.])

    def test_braking_and_apex_follow_the_visible_road(self):
        s = np.arange(161.)[:, None]
        for side in (-1., 1.):
            bend = side*.9*np.exp(-((s-80.)/9.)**2)
            line, load = _racing_line(s, bend, 4.5, 0.)
            self.assertLess(side*line[64, 0], -.1)
            self.assertGreater(side*line[80, 0], .9)
            self.assertLess(side*line[96, 0], 0.)
            self.assertGreater(load[80, 0], .95)
            self.assertGreater(load[64, 0], .45)
            self.assertLess(load[64, 0], load[80, 0])
            self.assertLess(load[96, 0], .1)
            np.testing.assert_array_equal(load[[0, 30, 130, 160]], 0.)
            # Narrow, asymmetrically inset pavement still fits both tracks.
            tight, _ = _racing_line(s, bend, 2.9, .18)
            self.assertLessEqual(abs(tight-.18).max(), .45)

    def test_both_wear_uvs_move_inside_the_measured_turns(self):
        section = _sections(self.parts, self.track)[0][0]
        old = attrs(self.parts[0])['position'].reshape(-1, 7, 3)
        lane = attrs(section)
        d, ix = cKDTree(lane['position']).query(old[:, 3])
        np.testing.assert_array_equal(d, 0.)
        u = lane['uv'][ix]
        alpha = lane['color'][ix] >> 24
        # The surveyed sine wave bends towards -Y, then +Y.
        for i, sign in ((33, -1.), (100, 1.)):
            self.assertGreater(sign*(u[i, 4]-.5), .03)
            self.assertGreater(sign*u[i, 6], .05)
            self.assertLess(sign*u[i, 7], -.05)
            self.assertGreater(alpha[i], alpha[67]+20)

    def test_pavement_damage_stays_local_and_preserves_the_wet_mapping(self):
        road = self.track.road
        original = _sections(self.parts, self.track)[0]
        mask = np.zeros((len(self.track.station), 7))
        mask[95, 2] = 1.
        road['pavement_wear'] = mask.tolist()
        worn = _sections(self.parts, self.track)[0]
        self.assertEqual(worn[1:], original[1:])
        a, b = attrs(original[0]), attrs(worn[0])
        for key in ('position', 'normal', 'tangent', 'uv'):
            np.testing.assert_array_equal(a[key], b[key])
        changed = a['color'] != b['color']
        target = attrs(self.parts[0])['position'].reshape(-1, 7, 3)[95, 2]
        np.testing.assert_array_equal(changed, np.all(a['position'] == target, axis=1))
        self.assertTrue(changed.any())
        np.testing.assert_array_equal((b['color'][changed] >> 8) & 255, 198)
        np.testing.assert_array_equal(a['color'] >> 24, b['color'] >> 24)
        for bad in (mask[:, :-1], mask+np.nan, mask*1.1, -mask):
            road['pavement_wear'] = bad
            with self.assertRaisesRegex(ValueError, 'pavement wear'):
                _sections(self.parts, self.track)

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

    def test_road_subdivided_on_original_surface_and_shoulders_watertight(self):
        sections, splits, counts, welded = _sections(self.parts, self.track)
        self.assertEqual(len(sections), 4)
        self.assertEqual(welded, 2*len(self.track.station))
        self.assertTrue(all(n > 0 for n in splits))
        self.assertEqual(counts['soil'], sum(len(arrays(p)[1]) for p in self.parts[2:]))
        old = arrays(self.parts[0])[0]
        new = arrays(sections[0])[0]
        self.assert_same_surface(self.parts[:2], sections[:3])
        # The five central columns remain in the pavement.
        self.assertEqual(np.max(cKDTree(new).query(old.reshape(-1, 7, 3)[:, 1:-1])[0]), 0.)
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
        self.assert_same_surface(original, sections)
        for p in sections[:3]:
            uv = attrs(p)['uv'][arrays(p)[1]]
            self.assertTrue((np.ptp(uv[..., 1].astype('f2'), axis=1) > 0).all())
        self.assertGreater(counts['soil'], sum(len(arrays(p)[1]) for p in parts[2:]))
        self.assert_wet_phases(sections)
        self.assert_shared_edges(sections, len(track.station))

        # Test the final mesh in centimetres. The original shoulders
        # reached 180 cm above and 90 cm below the level lane.
        lane = attrs(sections[0])['position']-ORIGIN*100
        steep = lane[(lane[:, 0] > 8000.) & (lane[:, 0] < 21000.)]
        self.assertLessEqual(np.max(abs(steep[:, 1])), 152.)
        for section, height in ((sections[1], 0.), (sections[2], 12.)):
            xyz = attrs(section)['position']-ORIGIN*100
            self.assertLessEqual(np.max(abs(xyz[:, 2])), height+1.e-7)
            flat = xyz[(xyz[:, 0] > 500.) & (xyz[:, 0] < 1500.)]
            if height:
                self.assertAlmostEqual(np.max(abs(flat[:, 1]))-200., 90.)
            else:
                self.assertLess(np.max(abs(flat[:, 1])), 200.)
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

    def test_both_edges_drift_gradually_even_on_a_constant_width_survey(self):
        from forest_pavement import _insets
        s = np.arange(0., 400., .8)
        w = np.full_like(s, 5.1)
        edges = np.full((2, len(s)), .85)
        margin = _insets(s, w, edges, np.zeros_like(edges))
        a, b = margin[:, 35:-35]
        self.assertGreater(np.ptp(a+b), .18)
        self.assertGreater(np.ptp(a-b), .19)
        self.assertGreater(min(a.min(), b.min()), .38)
        self.assertLessEqual(np.max(abs(np.diff(margin))/np.diff(s)), .0450001)

    def test_leaf_drifts_use_lane_height_and_leave_manual_items_and_stones_outside(self):
        for cross_slope in (0., .08):
            with self.subTest(cross_slope=cross_slope):
                self._check_leaf_drift(cross_slope)

    def _check_leaf_drift(self, cross_slope):
        from copy import deepcopy
        from forest_fill import MARK
        from ground_sampling import sample_heights
        import munster_forest as forest

        track, _ = _survey(cut=True)
        for surface in [track.road['driving_mesh'], *track.road['terrain'].values()]:
            surface['vertices'] = [(x, y, z+y*cross_slope) for x, y, z in surface['vertices']]
        track.ground = project.Ground(track.road)
        paths = {'leaf': forest.LEAVES, 'stone': forest.STONES, 'curl': forest.CURLS}
        assets = {key: dict(path=forest.ASSETS[k]) for key, k in paths.items()}
        xy = np.array([(s, y) for s in np.arange(80., 210., .7) for y in (-2.2, 2.2)])
        z = sample_heights(track.ground, xy)
        rows = [dict(id=MARK+'litter-munster-0-'+str(i), mesh=('leaf', 'curl')[i%2],
                     road_clearance_m=.2, station_m=x, offset_m=y, position=[x, y, h],
                     axes=np.eye(3).tolist(), scale=1.)
                for i, ((x, y), h) in enumerate(zip(xy, z, strict=True))]
        hand = deepcopy(dict(rows[0], id='manual'))
        stones = [deepcopy(dict(p, mesh='stone')) for p in rows[:30]]
        before = deepcopy(hand)
        forest.seat(rows+stones+[hand], assets, track)
        self.assertEqual(before, hand)
        self.assertTrue(all(abs(p['position'][1]) == 2.2 for p in stones))
        for side in (-1, 1):
            moved = [p for p in rows if p['offset_m']*side > 0 and abs(p['position'][1]) < 2.]
            self.assertGreater(len(moved), 10)
            self.assertLess(len(moved), len(rows)//2)
            for p in moved:
                self.assertGreater(p['position'][1]*side, 1.52)
                self.assertAlmostEqual(p['position'][2], .002+cross_slope*p['position'][1])
                up = np.array([0., -cross_slope, 1.])/np.hypot(1., cross_slope)
                np.testing.assert_allclose(p['axes'][2], up, atol=1.e-10)

    def test_inset_rate_and_width_budget_across_pinches_and_irregular_rows(self):
        from forest_pavement import _insets
        s = np.cumsum(np.resize([.4, .8, 1.8], 165))
        span = np.full_like(s, 5.5)
        span[80] = 3.25
        slope = np.zeros((2, len(s)))
        slope[0, 30:124] = 1.3
        widths = np.tile(span/6., (2, 1))
        widths[1, 48] = .24
        inset = _insets(s, span, widths, slope)
        self.assertTrue((inset[:, [0, -1]] == 0).all())
        self.assertTrue((inset[:, 1:-1] > 0).all())
        self.assertGreaterEqual(np.min(inset[:, 10:-10]), .18)
        self.assertGreater(inset[0, 42], inset[1, 42]+.15)
        self.assertGreaterEqual((span-inset.sum(axis=0)).min(), 2.85)
        self.assertTrue((inset < .87*widths).all())

        # A narrower row that still leaves room in the first column
        # should smooth out completely in the visible asphalt.
        span[80] = 4.9
        widths = np.tile(span/6., (2, 1))
        half = span/2 - _insets(s, span, widths, slope)
        self.assertLessEqual(np.max(abs(np.diff(half))/np.diff(s)), .0450001)

    def test_half_precision_wet_highlights_survive_closer_rows(self):
        track, parts = _survey(cut=True, dense=True)
        sections = _sections(parts, track)[0]
        self.assert_same_surface(parts, sections)
        for part in sections[:3]:
            uv = attrs(part)['uv'][arrays(part)[1]]
            self.assertTrue((np.ptp(uv[..., 1].astype('f2'), axis=1) > 0).all())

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
