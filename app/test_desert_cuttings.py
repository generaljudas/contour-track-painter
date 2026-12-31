"""Geometry, paint controls and exclusions for Elatia cuts on a synthetic road."""
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from test_gravel_banks import straight
from cook import arrays
from elatia_road_shoulder import attrs
import desert_cuttings as cuts


class Hillside:
    def __init__(self, grade, sign=1):
        self.grade = grade
        self.sign = sign

    def offsets(self, p, *, gaps):
        x, y, z = p.T
        gaps[:] = z-x*.04-np.maximum(0., y*self.sign-4.)*self.grade


class CutTests(TestCase):
    def test_only_rising_banks_with_enough_space_qualify(self):
        road = straight()
        def place(grade, end=371.):
            return list(cuts._placements(road, [40., end], Hillside(grade), np.zeros(3)))
        self.assertFalse(place(0.))
        self.assertFalse(place(-.5))
        self.assertFalse(place(1.95))
        self.assertFalse(place(.8, end=94.))
        self.assertTrue(place(.8))
        project = road._project
        def folded(points, **kwargs):
            s, which, distance, clear = project(points, **kwargs)
            clear[(points[:, 0] > 164.) & (points[:, 0] < 219.)] = .25
            return s, which, distance, clear
        with patch.object(road, '_project', side_effect=folded):
            spans = place(.75, end=316.)
            self.assertEqual(len(spans), 2)
            for _, s, *_ in spans:
                self.assertFalse(((s > 164.) & (s < 219.)).any())

    def test_cut_fits_on_either_bank_with_hidden_rims_and_no_inverted_faces(self):
        for sign in (-1, 1):
            road, origin = straight(), np.zeros(3)
            slope = Hillside(.71, sign)
            runs = list(cuts._placements(road, [40., 181.], slope, origin))
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0][2], sign)
            spot = np.array([156., 8.*sign])
            occupied = [(cKDTree([spot]), 1.2)]
            p, uv, f, rise = cuts._cut(*runs[0], origin, occupied)
            self.assertTrue(np.isfinite(p).all() and np.isfinite(uv).all())
            self.assertGreater(np.min(np.abs(p[:, 1])), 3.8)
            self.assertGreater(rise.max(), .2)
            self.assertLessEqual(rise.max(), .58)
            clearance = np.linalg.norm(p[:, :2]-spot, axis=1)
            self.assertTrue(np.all(rise.ravel()[clearance < 1.5] < 0.))
            cuts._bury(p, f, slope)
            _, gaps = cuts._rims(p, f, slope)
            self.assertLess(gaps.max(), -.029)
            raw = cuts._surface(p, f, uv, rise)
            positions, indices, _ = arrays(raw)
            np.testing.assert_allclose(positions, p*100.)
            np.testing.assert_array_equal(indices, f[:, [0, 2, 1]])
            data = attrs(raw)
            self.assertTrue((data['normal'][:, 2] > .05).all())
            np.testing.assert_allclose(np.linalg.norm(data['normal'], axis=1), 1.)
            np.testing.assert_allclose(np.linalg.norm(data['tangent'], axis=1), 1.)
            self.assertTrue(np.all(data['color'] >> 24 == 255))
            self.assertTrue((np.ptp((data['color'] >> 8) & 255) > 220))
            np.testing.assert_allclose(data['uv'][:, :2], uv)
            self.assertTrue((data['uv'][:, 2:] == [0., 1.]).all())
            self.assertEqual(raw, cuts._surface(p, f, uv, rise))

    def test_long_remote_cut_keeps_both_texture_axes_at_half_precision(self):
        slope = Hillside(.76)
        origin = np.zeros(3)
        count = 0
        for pts, s, side, grade, distance in cuts._placements(straight(), [40., 1160.], slope, origin):
            self.assertLess(len(s), 237)
            p, uv, tri, rise = cuts._cut(pts, s+13800., side, grade, distance, origin, [])
            self.assertEqual(cuts._collapsed(uv, tri), 0)
            self.assertGreater(cuts._collapsed(uv+[200., 0.], tri), 0)
            with self.assertRaisesRegex(ValueError, 'half precision'):
                cuts._surface(p, tri, uv+[200., 0.], rise)
            count += 1
        self.assertGreater(count, 8)

    def test_a_high_wall_behind_a_flat_verge_is_separate_from_the_low_cut(self):
        origin, road = np.zeros(3), straight()

        class Ridge:
            def offsets(self, p, *, gaps):
                gaps[:] = p[:, 2]-p[:, 0]*.04-np.clip(p[:, 1]-15., 0., 9.)*1.62

        source = Ridge()
        args = road, [40., 364.], source, origin
        self.assertFalse(list(cuts._placements(*args)))
        self.assertFalse(list(cuts._placements(road, [40., 364.], Hillside(.41), origin, upper=True)))
        ledges = list(cuts._all_runs(*args))
        self.assertGreater(len(ledges), 0)
        for run in ledges:
            verts, uv, faces, rise = cuts._cut(*run, origin, [])
            self.assertGreater(np.min(verts[:, 1]), 11.7)
            self.assertLessEqual(np.max(rise), .831)
            self.assertGreater(np.max(rise), .24)
            # A steep exposed face should not have regular vertical soil
            # strips, even at a low point of the background cover field.
            self.assertTrue((rise[14:-14].max(axis=1) > .02).all())
            self.assertEqual(cuts._collapsed(uv, faces), 0)
            cuts._bury(verts, faces, source)
            self.assertLess(cuts._rims(verts, faces, source)[1].max(), -.029)

    def test_only_an_interrupted_high_fold_can_continue_to_gentler_ground(self):
        road, gates, origin = straight(), [40., 160.], np.zeros(3)

        class Ridge:
            def offsets(self, p, *, gaps):
                x, y, z = p.T
                grade = np.clip(np.minimum(x-40., 160.-x)/24., .35, 1.)
                gaps[:] = z-x*.04-np.clip(side*y-14., 0., 9.)*1.6*grade

        for side in (-1, 1):
            args = road, gates, Ridge(), origin
            (run,) = cuts._all_runs(*args)
            p, s, bank, grade, reach = run
            self.assertEqual(bank, side)
            self.assertEqual(s[0], 70.)
            # A fold on the opposite bank must not extend either end.
            remote = cKDTree([[70., -side*17.], [130., -side*17.]])
            (same,) = cuts._all_runs(*args, folds=remote)
            for a, b in zip(run, same):
                np.testing.assert_array_equal(a, b)
            # Only the gate whose guard crossed the repaired area moves.
            (one,) = cuts._all_runs(*args, folds=cKDTree([[70., side*17.]]))
            self.assertLess(one[1][0], s[0])
            self.assertEqual(one[1][-1], s[-1])
            both = cKDTree([[70., side*17.], [130., side*17.]])
            (full,) = cuts._all_runs(*args, folds=both)
            q, at, _, slope, dst = full
            self.assertGreater(at[-1], s[-1])
            self.assertGreaterEqual(at[0]-gates[0], 10.)
            self.assertGreaterEqual(gates[-1]-at[-1], 10.)
            self.assertTrue((slope[[0, -1]] < .8).all())
            self.assertGreater(dst.min(), 11.7)
            np.testing.assert_allclose(np.diff(at), cuts.PITCH)
            np.testing.assert_array_equal(q[(at >= s[0]) & (at <= s[-1])], p)
            self.assertIsNotNone(cuts._cut(*full, origin, []))

    def test_wall_extension_does_not_move_a_cutoff_along_a_continuous_cliff(self):
        class Cliff:
            def offsets(self, p, *, gaps):
                gaps[:] = p[:, 2]-p[:, 0]*.04-np.clip(p[:, 1]-14., 0., 9.)*1.6

        args = straight(), [40., 160.], Cliff(), np.zeros(3)
        folds = cKDTree([[70., 17.], [130., 17.]])
        (original,) = cuts._all_runs(*args)
        (tested,) = cuts._all_runs(*args, folds=folds)
        np.testing.assert_array_equal(original[0], tested[0])

    def test_wall_relief_follows_the_survey_between_samples(self):
        # A narrow change of grade between the old .80 m rows.
        class Kink:
            def offsets(self, p, *, gaps):
                x, y, z = p.T
                gaps[:] = z-x*.04-np.clip(y-15., 0., 9.)*1.62-.51*np.maximum(0., 1.-abs(y-19.2)/.34)

        ground = Kink()
        origin = np.zeros(3)
        run = next(cuts._placements(straight(), [40., 204.], ground, origin, upper=True))
        positions, mapping, _, profile = cuts._cut(*run, origin, [])
        roots = [(cKDTree([[105., 19.2]]), .38)]
        p, uv, f, rise = cuts._refine_wall(positions, mapping, profile, ground, origin, roots)
        gap = np.empty(len(p))
        ground.offsets(p, gaps=gap)
        np.testing.assert_allclose(gap, rise.ravel(), atol=1.e-10)
        near = np.linalg.norm(p[:, :2]-[105., 19.2], axis=1) < .74
        self.assertTrue(near.any())
        self.assertLess(gap[near].max(), -.1)
        self.assertGreater(gap.max(), .25)
        self.assertEqual(cuts._collapsed(uv, f), 0)
        cuts._bury(p, f, ground)
        self.assertLess(cuts._rims(p, f, ground)[1].max(), -.029)

    def test_wall_fit_checks_inside_triangles_on_both_sides_of_the_soil(self):
        class Crease:
            def offsets(self, p, *, gaps):
                x, y, z = p.T
                ridge = .075*np.maximum(0., 1.-abs(x % 2.-.5)*2.)
                gaps[:] = z-np.where(x < 2., ridge, -ridge)

        face = np.array([[0., 0., .04], [1., 0., .04], [0., 1., .04]])
        p = np.vstack((face, face+[2., 0., -.08], face+[4., 0., 0.]))
        p[-1, 2] = -.04
        t = np.arange(9).reshape(-1, 3)
        before = p.copy()
        rise = p[:, 2].copy()
        self.assertTrue(cuts._seat_wall(p, t, rise, Crease()))
        mid = p[t[:, :2]].mean(axis=1)
        gap = np.empty(3)
        Crease().offsets(mid, gaps=gap)
        self.assertGreater(gap[0], .007)
        self.assertLess(gap[1], -.007)
        np.testing.assert_array_equal(p[-3:], before[-3:])
        np.testing.assert_array_equal(p[:, 2], rise)

    def test_grain_matches_surface_distances_on_an_oblique_wall(self):
        # A planar wall rising in both directions is exactly developable.
        # The three sides of every triangle should unroll without stretching.
        x, y = np.mgrid[0.:8.:.24, 0.:4.:.16]
        for side in (1, -1):
            p = np.stack((x, side*y, 1.65*x+2.*y), axis=2)
            f = cuts._topology(p)
            base = np.column_stack((x.ravel(), -side*y.ravel()))/69.
            uv = cuts._wall_uv(p, f, base)
            self.assertEqual(cuts._collapsed(uv, f), 0)
            self.assertTrue((cuts._uv_area(uv, f)*cuts._uv_area(base, f) > 0.).all())
            def lengths(field):
                a, b, c = field[f].transpose(1, 0, 2)
                return np.linalg.norm([a-b, b-c, c-a], axis=2)
            np.testing.assert_allclose(lengths(uv)*69., lengths(p.reshape(-1, 3)), atol=1.e-10)

    def test_only_a_new_surface_needs_the_updated_wall_writer(self):
        from new_stage_cook import writers
        from workflow import requires_rebuild

        current = writers(wear=True)
        old = dict(current, cut_surface=4)
        job = dict(stage='lidar-000000000000', writers=old)
        with patch('stage_protection.policies', return_value={}), patch('workflow._showcase', return_value=None):
            self.assertTrue(requires_rebuild(job))
            self.assertFalse(requires_rebuild(dict(job, camber={})))
            self.assertFalse(requires_rebuild(dict(job, writers=current)))
            self.assertTrue(requires_rebuild(dict(job, camber={}, writers=dict(current, cut_surface=99))))

    def test_wall_fade_crosses_the_contact_line_without_changing_low_banks(self):
        # Two copies of one steep strip. Only the final copy is a high wall.
        u, v = np.mgrid[0.:5.:.2, 0.:1.:.2]
        p = np.stack((u, v, 2.*v), axis=2)
        t = cuts._topology(p)
        p = p.reshape(-1, 3)
        depth = np.where(p[:, 0] < .1, -.08, .48)
        both = np.vstack((p, p+[10., 0., 0.]))
        plain = cuts._attributes(p, t, depth)[1]
        _, paint = cuts._attributes(both, np.vstack((t, t+len(p))), np.tile(depth, 2), len(p))
        np.testing.assert_array_equal(plain, paint[:len(p)])
        green = (paint[len(p):] >> 8) & 255
        self.assertTrue((green[p[:, 0] <= .2] == 255).all())
        self.assertTrue(((green > 0) & (green < 255)).any())
        self.assertTrue((green[p[:, 0] > 3.] == 0).all())

    def test_cut_rejects_folded_rows(self):
        road, origin = straight(), np.zeros(3)
        p, *_ = next(cuts._placements(road, [40., 360.], Hillside(.82), origin))
        self.assertIsNotNone(cuts._topology(p))
        p[47] = p[48]
        self.assertIsNone(cuts._topology(p))
