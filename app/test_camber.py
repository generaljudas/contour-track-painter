import unittest
import numpy as np

from camber_geometry import expanded_bounds, displacements, profile, verify_relief, Surface


class CamberTests(unittest.TestCase):
    def test_high_and_low_banks_expand_only_vertical_extent_and_radius(self):
        box = np.array([10., 20., 41950., 300., 400., 5340., 5364.])
        np.testing.assert_array_equal(expanded_bounds(box, np.array([41950.])), box)
        for height in (47299.37, 36594.):
            new = expanded_bounds(box, np.array([height]))
            np.testing.assert_array_equal(new[:5], box[:5])
            self.assertAlmostEqual(new[5], abs(height-box[2]))
            self.assertAlmostEqual(new[6], np.linalg.norm(new[3:6]))
        with self.assertRaises(ValueError):
            expanded_bounds(box, np.array([np.nan]))

    def setUp(self):
        self.s = np.arange(0., 421.)
        self.gates = [40., 160., 280., 400.]
        self.turns = [dict(at=110., length=90., degrees=4.),
                      dict(at=255., length=120., degrees=-3.)]
        self.rows = np.zeros((len(self.s), 13, 3))
        x, y = np.meshgrid(self.s, [-8,-6,-3.5,-2.5,-1.7,-.9,0,.9,1.7,2.5,3.5,6,8], indexing='ij')
        self.rows[:, :, 0] = x
        self.rows[:, :, 1] = y
        # Include longitudinal bumps, asymmetric wheel ruts and a crown.
        self.rows[:, :, 2] = 370 + .02*x + .04*np.sin(3*x+y) - .01*y*y

    def test_additive_tilt_preserves_bumps_at_all_seven_lane_samples(self):
        angles = profile(self.s, self.turns, self.gates)
        dz = displacements(self.rows, angles)
        changed = self.rows.copy()
        changed[:, :, 2] += dz
        self.assertLess(verify_relief(self.rows, changed, angles), 1e-10)
        np.testing.assert_array_equal(dz[:, [0,6,12]], 0)
        np.testing.assert_array_equal(dz[(self.s < 105) | (self.s > 355)], 0)
        self.assertAlmostEqual(dz[150, 9], -2.5*np.tan(np.deg2rad(4)))
        self.assertGreater(dz[295, 9], 0)
        changed[150, 5, 2] += .001
        with self.assertRaisesRegex(ValueError, 'bumps'):
            verify_relief(self.rows, changed, angles)

    def test_eased_ramps_and_overlaps(self):
        angles = profile(self.s, self.turns, self.gates)
        self.assertEqual(angles[105], 0)
        self.assertLess(angles[106], .02)
        self.assertEqual(angles[120], 2)
        np.testing.assert_array_equal(angles[135:166], 4)
        self.assertEqual(angles[180], 2)
        self.assertEqual(angles[195], 0)
        with self.assertRaisesRegex(ValueError, 'Overlapping'):
            profile(self.s, self.turns*3, self.gates)

    def test_reject_invalid_parameters_and_protect_gates(self):
        for invalid in [dict(at=5), dict(at=355), dict(degrees=9), dict(length=10),
                        dict(degrees=float('nan')), dict(length=True), dict(at='10')]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                profile(self.s, [self.turns[0] | invalid], self.gates)

    def test_mouse_pass_with_manual_turns(self):
        stroke = dict(at=110, length=8, samples=[0, 6, 5, -4, 0])
        angles = profile(self.s, self.turns+[stroke], self.gates)
        np.testing.assert_array_equal(angles[146:155], [4, 7, 8, 8, 8, 4.5, 0, 2, 4])
        for changes in [dict(samples=[1, 0, 0]), dict(length=9), dict(at=4)]:
            with self.assertRaises(ValueError):
                profile(self.s, [stroke | changes], self.gates)

    def test_duplicate_vertices_and_missing_samples(self):
        surface = Surface(self.rows, displacements(self.rows, profile(self.s, self.turns, self.gates)))
        sample = surface.points[[0, 3, 3, 0]].astype('f4')
        ids, found = surface.find(sample, .001)
        np.testing.assert_array_equal(ids, np.arange(4))
        np.testing.assert_array_equal(found, [0, 3, 3, 0])
        with self.assertRaisesRegex(ValueError, 'missing'):
            surface.check(np.array([True,False]))
