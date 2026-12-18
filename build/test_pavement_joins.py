import unittest

import numpy as np

from PavementJoins import gradients, join


class PavementJoins(unittest.TestCase):
    def test_detects_a_collapsed_coordinate_pair_on_a_banked_road(self):
        points = np.array([[0., 0., 0.], [0., 3., 4.], [2., 0., 0.]])
        uv = np.array([[0., 0., 0., 0.], [0., 5., 0., 0.], [2., 0., 2., 0.]])
        rates, minor = gradients(points, uv, np.array([[0, 1, 2]]))
        np.testing.assert_allclose(rates, [[1., 1., 1., 0.]], atol=1e-9)
        np.testing.assert_allclose(minor, [[1., 0.]], atol=1e-9)

    def test_collinear_uv_with_two_nonconstant_components(self):
        points = np.eye(3)
        uv = np.array([[0., 0.], [1., 1.], [2., 2.]])
        rates, minor = gradients(points, uv, np.array([[0, 1, 2]]))
        self.assertTrue(np.all(rates > 0))
        self.assertLess(minor[0, 0], 1e-6)

    def test_skips_degenerate_geometry_and_rejects_nonfinite_input(self):
        points = np.eye(3)
        uv = np.zeros((3, 2))
        faces = np.array([[0, 0, 0], [0, 1, 2]])
        self.assertEqual(len(gradients(points, uv, faces)[0]), 1)
        with self.assertRaisesRegex(ValueError, 'No usable'):
            gradients(points, uv, faces[:1])
        uv[0, 1] = np.nan
        with self.assertRaisesRegex(ValueError, 'Nonfinite'):
            gradients(points, uv, faces)

    def test_separate_vertex_records_at_one_join(self):
        pts = np.array([[0., 0., 0.], [0., 1., 0.], [0., 0., 0.], [.4, 0., 0.]])
        normals = np.tile([0., 0., 1.], (4, 1))
        normals[2] = [1., 0., 0.]
        result = join(pts, np.zeros((4, 2)), normals, [2, 3], [0, 1])
        self.assertEqual(result['matched'], 1)
        self.assertEqual(result['normal_mismatches'], 1)
        with self.assertRaisesRegex(ValueError, 'shared seam'):
            join(pts, np.zeros((4, 2)), normals, [3], [0, 1])


if __name__ == '__main__':
    unittest.main()
