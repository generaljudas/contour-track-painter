"""Synthetic geometry only. No game, decoder or user profile required."""

import unittest

import numpy as np

from PavementStudy import ASPHALT, OFFSETS, contacts, lateral_probes, metrics, refine_cross_sections, runs, stations


class PavementStudyTest(unittest.TestCase):
    def test_lateral_refinement_preserves_anchors_potholes_and_uneven_banks(self):
        rows = np.zeros((5, 7, 3))
        rows[:, :, 0] = np.arange(5)[:, None]
        rows[:, :, 1] = [-2.8, -1.8, -.85, 0., .85, 1.8, 2.6]
        rows[:, :, 2] = .025 * rows[:, :, 1]
        rows[2, 2, 2] -= .05
        rows[3, 4, 2] += .03
        dense = refine_cross_sections(rows)
        self.assertEqual(dense.shape, (5, 19, 3))
        np.testing.assert_array_equal(dense[:, ::3], rows)
        for j in (1, 2):
            left, right = rows[:, :-1, 2], rows[:, 1:, 2]
            z = dense[:, j::3, 2]
            self.assertTrue(np.all(z >= np.minimum(left, right)))
            self.assertTrue(np.all(z <= np.maximum(left, right)))
            linear = left + j/3.*(right-left)
            self.assertLessEqual(np.max(abs(z-linear)), .003000001)
            np.testing.assert_allclose(z[:2], linear[:2], atol=1.e-12)
        rows[1, 3] = rows[1, 2]
        with self.assertRaisesRegex(ValueError, 'Collapsed'):
            refine_cross_sections(rows)

    def test_plane_seam_stacked_faces_and_misses(self):
        plane = np.array([[[0, 0, 4], [1, 0, 4], [0, 1, 4.2]],
                          [[1, 0, 4], [1, 1, 4.2], [0, 1, 4.2]]])
        probes = np.array([[.5, .5, 4], [.8, .8, 4], [1.1, .8, 4], [.5, .5, 6]])
        names, z = contacts(probes, [(ASPHALT, plane)])
        self.assertEqual(list(names), [ASPHALT, ASPHALT, 'missing', 'missing'])
        np.testing.assert_allclose(z, [4.1, 4.16, np.nan, np.nan])
        for other in [('gravel', plane), (ASPHALT, plane + [0, 0, .003])]:
            names, z = contacts(probes, [(ASPHALT, plane), other])
            self.assertEqual(list(names[:2]), ['ambiguous']*2)
            self.assertTrue(np.isnan(z).all())

    def test_chainage_and_normal(self):
        xyz, right, length = stations(np.array([[0., 0., 0.], [30., 0., 40.]]))
        self.assertEqual(length, 50.)
        self.assertEqual(len(xyz), 100)
        np.testing.assert_allclose(xyz[50], [15, 0, 20])
        np.testing.assert_allclose(right[50], [0, 1])
        pair = lateral_probes(xyz, right, (-.8, .8))
        np.testing.assert_allclose(pair[100:102], [[15, -.8, 20], [15, .8, 20]])

    def test_isolated_dip_and_gravel_run(self):
        self.assertEqual(runs([True, False, True, True]), [[0., .5], [1., 2.]])
        xyz, _, _ = stations(np.array([[0., 0., 0.], [50., 0., 0.]]))
        z = np.zeros((len(xyz), len(OFFSETS)))
        labels = np.full(z.shape, ASPHALT, dtype=object)
        labels[:4] = 'PM_SurfaceGravelFine'
        labels[4, OFFSETS.index(.8)] = 'PM_SurfaceGravelFine'
        z[60, OFFSETS.index(-.8)] = -.025
        report = metrics(xyz, labels, z)
        self.assertEqual(report['both_wheels_gravel_m'], [[0., 2.]])
        self.assertEqual(report['one_wheel_gravel_one_paved_m'], [[2., 2.5]])
        self.assertEqual(report['dips_over_20_mm'], [
            dict(station_m=30., side='left', sag_mm=25., opposite_mm=0.)])

    def test_adverse_bank_and_gaps(self):
        theta = np.linspace(0., np.pi, 1001)
        for direction in (-1, 1):
            curve = 20*np.column_stack((np.sin(theta), -direction*np.cos(theta), theta*0))
            xyz, _, _ = stations(curve)
            z = np.tile(.05*np.array(OFFSETS), (len(xyz), 1))
            labels = np.full(z.shape, ASPHALT, dtype=object)
            labels[10, OFFSETS.index(-.8)] = 'gravel'
            result = metrics(xyz, labels, z)
            self.assertEqual(result['abs_crossfall_deg']['n'], len(xyz)-1)
            self.assertEqual(result['abs_crossfall_deg']['p50'], 2.862)
            self.assertEqual(result['abs_chord_error_mm']['n'], 2*(len(xyz)-4)-5)
            self.assertEqual(result['crown_mm']['p50'], 0.)
            self.assertEqual(result['bend_stations'], len(xyz)-40)
            key = 'adverse_over_1_deg' if direction == 1 else 'favourable_over_1_deg'
            self.assertEqual(result[key], result['bend_stations'])


if __name__ == '__main__':
    unittest.main()
