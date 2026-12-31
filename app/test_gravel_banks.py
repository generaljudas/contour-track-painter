"""Exercise the fitted shoulder on a synthetic road without any game files."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import struct

import numpy as np
from scipy.spatial import cKDTree

import project  # configure portable tools before reading mesh sections
import gravel_banks as banks
import gravel_marks as marks
from greece_soft_fill import _RoadProfiles
from stagegen.build.writers import _hdr_for


def straight():
    s = np.arange(1201.)
    points = np.column_stack([s, s*0., s*.04])
    right = np.tile([0., 1., 0.], (len(s), 1))
    track = SimpleNamespace(station=s, width=s*0.+5., points=points, info={},
                            road={'road_right': right}, index=cKDTree(points[:, :2]))
    return _RoadProfiles(track, measure=False)


class Plane:
    def __init__(self, slope):
        self.slope = slope

    def offsets(self, points, *, gaps):
        x, y, z = points.T
        gaps[:] = z-x*.04-y*self.slope


class DepositTests(TestCase):
    def test_deposits_start_in_the_blend_without_touching_the_lane(self):
        for extension, setback in ((0., 0.), (.3, 0.), (1.2, 0.), (5.5, 4.3), (12., 10.8)):
            self.assertAlmostEqual(banks._deposit_offset(extension), setback)
            strips = list(banks._deposits(straight(), [40., 1160.], Plane(0.), np.zeros(3), [],
                                          banks._deposit_offset(extension)))
            self.assertTrue(strips)
            for p, _, _, side in strips:
                cross = p[:, :, 1]*side-2.5
                self.assertGreater(cross.min(), .025)
                self.assertLess(np.median(cross[:, 0]), max(.20, extension-1.))

    def test_strip_tapers_below_ground_and_keeps_clear(self):
        support = Plane(.18)
        blocked = [(cKDTree([[x, 3.6] for x in range(350, 490)]), .9)]
        strips = list(banks._deposits(straight(), [40., 1160.], support, np.zeros(3), blocked, .15))
        self.assertGreater(len(strips), 3)
        for p, uv, station, side in strips:
            self.assertTrue((p[:, :, 1]*side > 2.65+.025).all())
            if side == 1:
                self.assertFalse(((station > 350.) & (station < 490.)).any())
            self.assertGreater(station[0], 80.)
            self.assertLess(station[-1], 1120.)
            self.assertTrue(np.all(np.diff(uv[:, :, 1], axis=0) > 0.))
            points = p.reshape(-1, 3)
            triangles = banks._strip(len(p), 0)
            self.assertEqual(len(triangles), 2*(len(p)-1)*(banks.COLUMNS-1))
            _, rim = banks._rims(points, triangles, support)
            self.assertLess(rim.max(), -.048)
            gap = np.empty(len(points))
            support.offsets(points, gaps=gap)
            # A visible bank must join the loose edge within a short step.
            profile = gap.reshape(p.shape[:2])
            active = profile.max(axis=1) > .04
            toe = np.argmax(profile[active] > 0., axis=1)
            first = p[active, :, 1][np.arange(len(toe)), toe]*side
            self.assertLess(np.median(first)-2.65, .39)
            self.assertGreater(gap.max(), .04)
            self.assertLess(gap.max(), .31)
            points[0, 2] += .19
            banks._bury(points, triangles, support)
            self.assertLess(banks._rims(points, triangles, support)[1].max(), -.029)

    def test_lane_readback_checks_the_chord_between_vertices(self):
        from camber_scenery import Ground
        deck = Ground.__new__(Ground)
        deck._index(np.array([[[0., -1., 0.], [2., -1., 0.], [1., 1., 0.]]]),
                    np.zeros((1, 3)), whole_route=True)
        p = np.array([[0., 0., -.1], [2., 0., -.1]])
        edge = np.array([[0, 1]])
        self.assertEqual(banks._lane_contacts(p, edge, deck), 1)
        self.assertEqual(banks._lane_contacts(p+[0., 2., 0.], edge, deck), 0)

    def test_unsupported_and_steep_roadside_are_skipped(self):
        for slope in (.67, np.nan):
            args = straight(), [40., 1160.], Plane(slope), np.zeros(3), [], .2
            self.assertEqual(list(banks._deposits(*args)), [])
            self.assertEqual(list(banks._outcrops(*args)), [])
        args = straight(), [40., 118.], Plane(.1), np.zeros(3), [], .2
        self.assertEqual(list(banks._deposits(*args)), [])
        self.assertEqual(list(banks._outcrops(*args)), [])

    def test_exposed_rock_selects_rising_edges_and_fits_grade(self):
        for sign in (-1, 1):
            args = straight(), [40., 1160.], Plane(.12*sign), np.zeros(3), [], .5
            chosen = list(banks._outcrops(*args))
            self.assertGreaterEqual(len(chosen), 4)
            self.assertEqual([r['station'] for r in chosen],
                             [r['station'] for r in banks._outcrops(*args)])
            for row in chosen:
                x, y, z = row['position']
                self.assertGreater(sign*y-row['width']/2., 3.33)
                self.assertAlmostEqual(z, x*.04+y*.12*sign)
                self.assertAlmostEqual(row['grade'], np.arctan(.04))
                self.assertEqual(row['material'], marks.OUTCROP)

    def test_only_known_projection_layouts_can_be_adjusted(self):
        component = SimpleNamespace(name='NewDecalComponent', class_index=0x6acba4f2688fccc9,
                                    template_index=0x7c59153890a9c03d)
        for modern in (False, True):
            fields = [0, 1, 9, 15, 16, 17] if modern else [0, 15, 16, 17]
            block = (_hdr_for(fields)+struct.pack('<i', -8)
                     +(struct.pack('<i4f', 3, -1., .83, 1., 1.) if modern else b'')
                     +struct.pack('<9d', *range(9))+bytes(8))
            pk = SimpleNamespace(export_bytes=lambda e: block)
            with patch('native.import_path', return_value=marks.MARK):
                material, pos = marks.projection(pk, component)
                self.assertEqual(material, marks.MARK)
                np.testing.assert_array_equal(pos, [0., 1., 2.])
            with patch('native.import_path', return_value='unexpected'):
                with self.assertRaisesRegex(ValueError, 'material'):
                    marks.projection(pk, component)
            block += b'X'
            with self.assertRaisesRegex(ValueError, 'layout'):
                marks.projection(pk, component)
