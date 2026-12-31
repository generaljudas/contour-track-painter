"""Use a synthetic hill to exercise fitting without any stock geometry."""
import struct
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from desert_foothill import _lookouts, _support, painted_tail, place


class FoothillTests(TestCase):
    def setUp(self):
        station = np.arange(1001.)
        road = np.column_stack([station-500., station*0., station*0.])
        self.track = SimpleNamespace(points=road, station=station, index=cKDTree(road[:, :2]),
                                     road=dict(centre=road, station=station))
        x, y = np.meshgrid(np.arange(-4500., 4501., 75.), np.arange(-4500., 4501., 75.))
        self.points = np.column_stack([x.ravel(), y.ravel(), x.ravel()*0.])
        indices = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
        corners = indices[:, None]+np.array([0, 1, x.shape[0]+1, x.shape[0]])
        self.faces = np.vstack((corners[:, :3], corners[:, [0, 2, 3]]))
        self.distance = self.track.index.query(self.points[:, :2])[0]
        ring = np.arange(192)*np.pi/96.
        border = np.column_stack([350.*np.cos(ring), 770.*np.sin(ring), -28.+28.*np.cos(ring)])
        shape = np.vstack((border, [0., 0., 149.], [0., -320., 95.], [0., 320., 110.]))
        self.profile = (shape, border, np.zeros(3), np.eye(3), 1.)

    def attach(self, radius=4500.):
        with patch('desert_foothill._profile', return_value=self.profile):
            return place(self.track, self.points, self.faces, self.distance, np.zeros(2), radius, 0)

    def test_support_keeps_the_near_hills_and_preserves_the_original_shape(self):
        old = self.points.copy()
        _support(self.points, self.distance, self.profile[1]+[1500., 0., 72.])
        np.testing.assert_array_equal(old[self.distance <= 1090.], self.points[self.distance <= 1090.])
        self.assertTrue(np.all(self.points[:, 2] >= 0.))
        self.assertGreater(self.points[:, 2].max(), 59.)
        np.testing.assert_array_equal(old[:, :2], self.points[:, :2])

    def test_an_unseated_foothill_leaves_every_vertex_untouched(self):
        before = self.points.copy()
        self.assertFalse(self.attach(1100.))
        with patch('desert_foothill.sample_heights', side_effect=lambda g, xy: np.full(len(xy), np.nan)):
            self.assertFalse(self.attach())
        np.testing.assert_array_equal(self.points, before)

    def test_covered_rim_is_repeatable_and_outside_the_road_corridor(self):
        first = self.points.copy()
        site, = self.attach()
        after = self.points.copy()
        np.testing.assert_array_equal(self.points[self.distance < 1090.], first[self.distance < 1090.])
        self.assertGreater(after[:, 2].max(), 22.)
        rim = self.profile[1]@site['axes']+site['position']
        self.assertGreater(self.track.index.query(rim[:, :2])[0].min(), 1350.)
        self.points = first
        self.assertEqual([site], self.attach())
        np.testing.assert_array_equal(self.points, after)

    def test_color_buffer_is_deterministic_and_smooths_across_uv_seams(self):
        vertices = np.array([[0., 0., -115.], [0., 0., 205.], [10., 0., -15.], [10., 0., -15.]])
        normals = np.array([[0., 0., 1.], [0., 0., 1.], [-.8, 0., .6], [.8, 0., .6]])
        mesh = dict(vertices=vertices*100., normals=normals)
        payload = painted_tail('one', mesh)
        self.assertEqual(payload, painted_tail('one', mesh))
        self.assertNotEqual(payload[14:46], painted_tail('two', mesh)[14:46])
        self.assertEqual(struct.unpack_from('<iiiBB', payload), (0, 0, 1, 5, 0))
        self.assertEqual(struct.unpack_from('<BBBIIII', payload, 46), (1, 5, 0, 4, 4, 4, 4))
        bgra = np.frombuffer(payload, 'u1', count=16, offset=65).reshape(4, 4)
        self.assertEqual(list(bgra[:, 0]), [255]*4)
        self.assertEqual(list(bgra[:, 3]), [0]*4)
        self.assertEqual(list(bgra[:2, 1]), [0, 255])
        np.testing.assert_array_equal(bgra[2], bgra[3])
        self.assertEqual(payload[81:], struct.pack('<ii', 1, 0))

    def test_low_cover_follows_the_intersection_and_the_strips_follow_the_crest(self):
        from desert_foothill import _crown, _lower_stands
        from ground_sampling import sample_heights
        from project import Ground
        x, y = np.meshgrid(np.linspace(1700., 2900., 31), np.linspace(-880., 880., 45))
        z = 114.-.25*abs(x-2220.)+9.*np.sin(y/75.)
        vertices = np.column_stack([x.ravel(), y.ravel(), z.ravel()])
        indices = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
        corners = indices[:, None]+np.array([0, 1, x.shape[1]+1, x.shape[1]])
        faces = np.vstack((corners[:, :3], corners[:, [0, 2, 3]]))

        def surface(v):
            return Ground(dict(self.track.road, terrain={'hill': dict(vertices=v, triangles=faces)}))

        hill = surface(vertices)
        valley = surface(vertices*[1., 1., 0.])
        args = self.track, hill, valley, vertices
        trees, strips = _lower_stands(*args), _crown(*args)
        self.assertEqual(trees, _lower_stands(*args))
        self.assertEqual(strips, _crown(*args))
        self.assertTrue(trees and strips)
        self.assertTrue(all(p['id'].startswith('proxy-') and p['mesh'] == 0 for p in trees))
        self.assertTrue(all(p['id'].startswith('treeline-') and p['mesh'] == 1 for p in strips))
        low = np.array([p['position'] for p in trees])
        np.testing.assert_allclose(low[:, 2]+.54, np.maximum(0., sample_heights(hill, low[:, :2])))
        self.assertTrue((low[:, 2] < 55.).all())
        high = np.array([p['position'] for p in strips])
        # Looking along the road, the end of this rectangular test hill
        # also forms a silhouette. Check the main ridge clear of either end.
        interior = high[np.abs(high[:, 1]) < 750.]
        self.assertGreater(len(interior), .5*len(high))
        self.assertTrue((interior[:, 2] > 75.).all())
        self.assertTrue((np.abs(interior[:, 0]-2220.) < 115.).all())
        axis = np.array([p['axes'][0][:2] for p in strips])
        size = np.array([p['scale'] for p in strips])
        for offset in (-.5, 0., .5):
            base = sample_heights(hill, high[:, :2]+axis*size[:, None]*offset)
            self.assertTrue((high[:, 2] < base).all())
            self.assertTrue((high[:, 2]+size > base).all())

    def test_planted_ridge_only_screens_the_lower_view_before_the_valley(self):
        from desert_foothill import valley_lift
        previous = self.points.copy()
        previous[self.distance > 920., 2] = 58.
        previous[self.distance < 740., 2] = -58.
        snapshot = previous.copy()
        lift = valley_lift(self.track, previous, self.distance, 0)
        np.testing.assert_array_equal(previous, snapshot)
        np.testing.assert_array_equal(lift, valley_lift(self.track, previous, self.distance, 0))
        self.assertGreater(lift.max(), 50.)
        self.assertTrue(((lift >= 0.) & (lift <= 146.)).all())
        self.assertFalse(lift[(self.distance <= 165.) | (self.distance >= 1090.)].any())
        self.assertLess(lift[(self.distance > 240.) & (self.distance < 360.)].max(), 70.)
        self.assertFalse(np.array_equal(lift, valley_lift(self.track, previous, self.distance, 1)))
        high = previous.copy()
        high[self.distance <= 1090., 2] = 160.
        self.assertFalse(valley_lift(self.track, high, self.distance, 0).any())
        near = self.distance < 900.
        self.assertFalse(valley_lift(self.track, previous[near], self.distance[near], 0).any())

    def test_the_long_route_keeps_a_small_set_of_viewpoints(self):
        self.track.station = np.arange(1001.)*35.
        eyes, heading = _lookouts(self.track)
        self.assertEqual(len(eyes), 48)
        np.testing.assert_allclose(heading[:, 0], 1.)
