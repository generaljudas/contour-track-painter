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

    def test_cut_rejects_folded_rows(self):
        road, origin = straight(), np.zeros(3)
        p, *_ = next(cuts._placements(road, [40., 360.], Hillside(.82), origin))
        self.assertIsNotNone(cuts._topology(p))
        p[47] = p[48]
        self.assertIsNone(cuts._topology(p))
