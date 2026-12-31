"""Geometry and sharing invariants for a non-colliding 360-degree surround."""
import copy
import unittest
from types import SimpleNamespace

import numpy as np
from horizon import _inside, PRESETS
from dune_surround import _forest_ridges, _terrain, prepare_terrain
from far_away import validate_config
from collaboration import merge


def road():
    return dict(centre=[[-40, 0, 0], [40, 0, 2]], terrain={}, driving_mesh=dict(
        vertices=[[-50, -10, 0], [50, -10, 2], [50, 10, 2], [-50, 10, 0]],
        triangles=[[0, 1, 2], [0, 2, 3]]))


def terrain(value):
    return _terrain(SimpleNamespace(road=value, points=np.asarray(value['centre'])))


class HorizonTests(unittest.TestCase):
    def test_heights_blend_across_switchback_midline(self):
        from dune_surround import _bank_elevations
        rim = np.array([[x, side*160., side*70.] for x in range(-360, 361, 12) for side in [-1., 1.]])
        xy = np.array([[0., y] for y in [-160, -1, 0, 1, 160]])
        z = _bank_elevations(rim, xy, 160.-abs(xy[:, 1]), np.array([-70., -70., -70., 70., 70.]))
        self.assertEqual(z[0], -70.)
        self.assertEqual(z[-1], 70.)
        self.assertAlmostEqual(z[2], 0.)
        self.assertLess(np.ptp(z[1:4]), 2.)

    def test_valley_descends_on_the_low_side_without_touching_flat_surveys_or_seams(self):
        from dune_surround import _open_valley
        x = np.arange(0., 1800., 5.)
        track = SimpleNamespace(points=np.c_[x, x*0., 180.+.06*x])
        rim = np.vstack([track.points+[0., -70., -24.], track.points+[0., 70., 24.]])
        xy = np.array([[900., y] for y in (-1100., 1100., -89., 88.)])
        d = np.abs(xy[:, 1])-70.
        edge = np.full(len(xy), 200.)
        high = np.full(len(xy), 250.)
        def lower():
            return _open_valley(track, rim, xy, d, xy, edge, high)
        z = lower()
        self.assertLess(z[0], 120.)
        np.testing.assert_array_equal(z[1:], high[1:])
        track.points = track.points[::-1]
        np.testing.assert_allclose(lower(), z)
        track.points[:, 2] = 210.
        rim[:, 2] = 210.
        np.testing.assert_array_equal(lower(), high)

    def test_far_bank_screens_only_the_open_mountain_end_beyond_the_tree_band(self):
        from desert_relief import DISTANT, screen_ends
        track = SimpleNamespace(points=np.array([[0., 0., 180.], [0., -200., 180.]]),
                                station=np.array([0., 200.]))
        xy = np.array([[0., -2300.], [0., -4500.], [1700., -4500.], [0., 4500.], [0., -4800.]])
        d = np.linalg.norm(xy, axis=1)
        # Transform the high point on the east side of the last tile.
        site = dict(mesh=DISTANT+'03', height_scale=1.5, scale=.6, axes=np.eye(3).tolist(),
                    position=[-22.2, 0., 180.-378.*1.5*.6])
        ground = np.array([130., 130., 130., 130., 290.])
        original = ground.copy()
        screen_ends(track, [dict(site, mesh=DISTANT+'04')], xy, ground, d)
        np.testing.assert_array_equal(ground, original)
        screen_ends(track, [site], xy, ground, d)
        self.assertGreater(ground[1], 180.)
        np.testing.assert_array_equal(ground[[0, 2, 3, 4]], original[[0, 2, 3, 4]])

    def test_desert_fill_ridges_keep_the_survey_seam(self):
        value = road()
        track = SimpleNamespace(road=value, points=np.asarray(value['centre']))
        v, faces, normals, report = prepare_terrain(track, elatia=True)(2)
        self.assertTrue(report['elatia_ridges'])
        self.assertEqual(report['open_survey_edges'], 0)
        self.assertGreater(report['relief_m'], 200)
        for corner in value['driving_mesh']['vertices']:
            self.assertTrue((v == corner).all(axis=1).any())
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.)


    def test_forest_rounds_ridge_geometry_and_shading_beyond_tree_support(self):
        # A descending ridge with alternating high and low crests. Smoothing
        # only its vertex normals would leave the entire sawtooth visible.
        x, y = np.meshgrid(np.arange(0., 2049., 32.), np.arange(0., 1025., 32.))
        z = 240. - .15*x + 12.*np.cos(x*np.pi/32.)
        vertices = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
        idx = np.arange(x.size).reshape(x.shape)
        a, b, c, d = [i.ravel() for i in (idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:])]
        faces = np.vstack((np.column_stack((a, b, c)), np.column_stack((c, b, d))))
        original = vertices.copy()
        far, normal = _forest_ridges(vertices, faces, x.ravel())
        near = x.ravel() <= 345.
        np.testing.assert_array_equal(vertices[near], original[near])
        np.testing.assert_array_equal(vertices[:, :2], original[:, :2])
        # Check both height and the derivative on the interior of the slope.
        inside = (x.ravel() >= 704.) & (x.ravel() <= 1504.)
        np.testing.assert_allclose(vertices[inside, 2], 240.-.15*x.ravel()[inside], atol=.01)
        slopes = normal[inside[far]]
        np.testing.assert_allclose(slopes[:, 0]/slopes[:, 2], .15, atol=.001)
        np.testing.assert_allclose(slopes[:, 1], 0., atol=.001)
        np.testing.assert_allclose(np.linalg.norm(normal, axis=1), 1.)

    def test_surround_has_no_holes_and_never_covers_the_survey(self):
        original = road(); frozen = copy.deepcopy(original)
        v, f, normals, report = terrain(original)
        top = f[:-512]
        mid = v[top, :2].mean(axis=1)
        self.assertFalse(np.any((np.abs(mid[:, 0]) < 49.999) & (np.abs(mid[:, 1]) < 9.999)))
        self.assertEqual(report['open_survey_edges'], 0)
        self.assertEqual(report['coverage_degrees'], 360)
        self.assertFalse(report['collision'])
        self.assertEqual(normals.shape, v.shape)
        self.assertTrue(np.isfinite(v).all())
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.)
        self.assertEqual(original, frozen)

    def test_variations_change_only_distant_ground_and_round_trip(self):
        track = SimpleNamespace(road=road(), points=np.asarray(road()['centre']))
        render = prepare_terrain(track)
        v, f, _, _ = render(0)
        other, faces, normals, report = render(3)
        np.testing.assert_array_equal(render(0)[0], v)
        np.testing.assert_array_equal(_terrain(track, variation=3)[0], other)
        np.testing.assert_array_equal(v[:, :2], other[:, :2])
        np.testing.assert_array_equal(f, faces)
        self.assertGreater(np.abs(v[:, 2]-other[:, 2]).max(), 20)
        self.assertEqual(report['variation'], 3)
        self.assertEqual(report['open_survey_edges'], 0)
        self.assertTrue(np.isfinite(normals).all())
        validate_config(dict(preset='elatia_360', variation=3))
        for invalid in (-1, 8, True, '2', 1.5):
            with self.assertRaises(ValueError):
                validate_config(dict(preset='elatia_360', variation=invalid))

    def test_concave_footprint_and_interior_hole_remain_protected(self):
        r = road()
        r['driving_mesh'] = dict(vertices=[[0,0,0],[40,0,0],[40,10,0],[10,10,0],[10,40,0],[0,40,0]],
            triangles=[[0,1,3],[1,2,3],[0,3,5],[3,4,5]])
        *_, report = terrain(r)
        self.assertEqual(report['open_survey_edges'], 0)
        outer = np.array([[[0,0],[10,0]],[[10,0],[10,10]],[[10,10],[0,10]],[[0,10],[0,0]]])
        inner = np.array([[[3,3],[7,3]],[[7,3],[7,7]],[[7,7],[3,7]],[[3,7],[3,3]]])
        np.testing.assert_array_equal(_inside(np.array([[1,1],[5,5],[20,20]]), np.vstack([outer,inner])), [True,False,False])

    def test_horizontal_bands_match_all_ray_crossings(self):
        rng = np.random.default_rng(24)
        angles = np.arange(160)*2*np.pi/160
        ring = np.column_stack([np.cos(angles), np.sin(angles)])*rng.uniform(1, 3, (160, 1))
        edges = np.stack([ring, np.roll(ring, 1, axis=0)], axis=1)
        q = np.vstack([rng.uniform(-4, 4, (2301, 2)), ring])
        a, b = edges[:, 0], edges[:, 1]
        crosses = (a[:, 1] > q[:, None, 1]) != (b[:, 1] > q[:, None, 1])
        x = a[:, 0]+(q[:, None, 1]-a[:, 1])*(b-a)[:, 0]/(b-a)[:, 1]
        expected = np.count_nonzero(crosses & (q[:, None, 0] < x), axis=1) % 2 == 1
        np.testing.assert_array_equal(_inside(q, edges), expected)

    def test_blend_retains_target_background_and_reports_the_difference(self):
        base = dict(format='elatia-painter/1', stage='lidar-0123456789ab', revision='fixture', added=[], removed=[])
        mine = dict(base, far_away={'preset':'wales_360'})
        incoming = dict(base, far_away={'preset':'elatia_360'})
        result = merge(base, mine, incoming)
        self.assertEqual(result['conflicts'], [])
        self.assertEqual(result['summary']['kept_settings'], ['far_away'])
        self.assertEqual(result['project']['far_away'], mine['far_away'])
        for preset in PRESETS: validate_config({'preset':preset})
        for value in ({'preset':'untrusted'}, {'preset':'wales_360','distance_m':600}):
            with self.assertRaises(ValueError): validate_config(value)


if __name__ == '__main__': unittest.main()
