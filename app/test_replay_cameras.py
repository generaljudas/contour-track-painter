"""Survey and component regression tests without game files."""
import math
import struct
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from project import Track
from lidar_scene import build_scene
from replay_cameras import MAX_SHOT_M, MIN_SHOT_M, _eye_heights, _obstacles, _scenery, plan
from replay_native import _component, apply
from scene import Ground
from stagegen.extract.unversioned import Reader


def route(length=110, *, grade=0., bank=0., verge=12.):
    x = np.linspace(0, length, int(length / 2) + 1)
    offsets = np.linspace(-verge, verge, 13)
    road, _ = build_scene(dict(center=np.column_stack((x, x * 0, x * grade)), width_m=6,
                               offsets=offsets, heights=x[:, None] * grade + offsets * bank,
                               surface='gravel'), decorate=False)
    track = Track.__new__(Track)
    track.road = road
    track.ground = Ground(road)
    track.points = np.asarray(road['centre'])
    track.index = cKDTree(track.points[:, :2])
    track.station = np.asarray(road['station'])
    track.width = np.asarray(road['widths'])
    return track


class ReplayTests(unittest.TestCase):
    def test_dense_edges_match_individual_intersections(self):
        rng = np.random.default_rng(472)
        eye = np.array([5., -2.])
        targets = np.column_stack((np.linspace(-70., 60., 48),
                                   np.linspace(-9., 7., 48), np.ones(48)))
        edges = rng.uniform(-150, 150, (1400, 2, 3))
        edges[:, 1] = edges[:, 0] + rng.uniform(-4, 4, (len(edges), 3))
        # A long edge can cross every sight line with both ends far outside
        # the view. Include endpoint contacts and a zero-width projection.
        edges[:3] = [[[-80., -4., 6.], [80., -4., 6.]],
                     [[-2., 8., 7.], [5., -2., 8.]],
                     [[-50., -2., 2.], [85., -2., 3.]]]
        for flat in (False, True):
            if flat:
                targets[:, 1] = eye[1]
            expected = np.maximum.reduce([_eye_heights(eye, targets, block)
                                          for block in np.array_split(edges, 70)])
            np.testing.assert_array_equal(_eye_heights(eye, targets, edges), expected)

    def test_grade_plane_culling_preserves_all_heights_above_the_tripod_floor(self):
        rng = np.random.default_rng(457)
        eye = np.array([13., -6.])
        targets = np.column_stack([np.linspace(-100., 90., 42), rng.normal(0., 2., 42), np.zeros(42)])
        edges = rng.uniform(-110., 110., (2100, 2, 3))
        edges[:, 1] = edges[:, 0] + rng.uniform(-6., 6., (len(edges), 3))
        edges[:, :, 1:] *= .09
        for grade in (-.34, 0., .18):
            targets[:, 2] = targets[:, 0] * grade + np.sin(targets[:, 0])
            terrain = edges.copy()
            terrain[:, :, 2] += grade * edges[:, :, 0]
            full = np.maximum.reduce([_eye_heights(eye, targets, section)
                                      for section in np.array_split(terrain, 30)])
            for floor in (-30., 4., 40.):
                clipped = _eye_heights(eye, targets, terrain, floor=floor)
                np.testing.assert_array_equal(np.maximum(full, floor), np.maximum(clipped, floor))

    def test_floor_keeps_the_crossing_endpoint_and_degenerate_projection(self):
        targets = np.array([[0., 0., .8], [0., 1., .8], [0., 0., .8]])
        terrain = np.array([[[3., -1., -18.], [3., .01, 3.]], [[5., -2., .55], [5., 2., .55]]])
        full = _eye_heights([6., 0.], targets, terrain)
        self.assertGreater(full[0], 2.4)
        np.testing.assert_array_equal(_eye_heights([6., 0.], targets, terrain, floor=2.4), full)

    def test_short_route_has_distinct_views_including_runoff(self):
        track = route()
        shots = plan(track)
        self.assertEqual(len(shots), 2)
        self.assertEqual(shots[0].start, 0)
        self.assertEqual(shots[0].end, shots[1].start)
        self.assertEqual(shots[1].end, track.station[-1])
        self.assertLess(shots[0].offset * shots[1].offset, 0)
        for shot in shots:
            self.assertTrue(shot.start < shot.station < shot.end)
            self.assertGreater(abs(shot.offset), 3)
            self.assertLess(abs(shot.offset), 10)
            self.assertEqual(shot.blocked_rays, 0)

    def test_long_sloping_route_uses_three_dimensional_distances_and_local_ground(self):
        track = route(9600, grade=.13, bank=.18)
        shots = plan(track)
        self.assertGreater(len(shots), 37)
        self.assertLess(len(shots), 50)
        self.assertAlmostEqual(shots[-1].end, 9600 * math.hypot(1, .13))
        self.assertEqual([s.start for s in shots], [0, *[s.end for s in shots[:-1]]])
        for s in shots:
            self.assertGreaterEqual(s.end - s.start, MIN_SHOT_M)
            self.assertLessEqual(s.end - s.start, MAX_SHOT_M + .001)
            self.assertGreater(s.eye[2], track.ground.sample(*s.eye[:2])[0] + 2.)
            self.assertGreater(s.eye[2], s.targets[2, 2])
            self.assertEqual(s.blocked_rays, 0)

    def test_timing_lines_have_a_continuous_view(self):
        # Without a timing adjustment these lines coincide with the cuts.
        shots = plan(route(1200), timing=[240., 480., 720., 960.])
        opening, = (s for s in shots if s.start < 240. < s.end)
        finish, = (s for s in shots if s.start < 960. < s.end)
        self.assertGreaterEqual(opening.end - 240., 60.)
        self.assertGreaterEqual(960. - finish.start, 60.)
        self.assertTrue(all(MIN_SHOT_M <= s.end - s.start <= MAX_SHOT_M for s in shots))

    def test_obstruction_moves_one_cut_and_replans_the_following_shot(self):
        def blocked(xy, targets, props):
            return int(targets[0, 0] == 0 and targets[-1, 0] > 200), False

        with patch('replay_cameras._scenery', side_effect=blocked):
            shots = plan(route(800))
        first, second = shots[:2]
        self.assertTrue(150 < first.end <= 200)
        self.assertEqual(first.end, second.start)
        self.assertAlmostEqual(second.end - second.start, MAX_SHOT_M)
        self.assertEqual(shots[-1].end, 800.)
        self.assertTrue(all(not s.scenery_rays and s.end - s.start >= MIN_SHOT_M for s in shots))

    def test_narrow_verge_and_painted_trees(self):
        track = route(verge=4.)
        trees = [dict(asset='/Game/Foliage/Trees/Pine', scale=1, x=x, y=-3.6) for x in range(111)]
        shots = plan(track, trees)
        for s in shots:
            self.assertTrue(3 < s.offset < 4)
            self.assertEqual(s.scenery_rays, 0)

    def test_ground_litter_only_clears_the_replay_sightline(self):
        from replay_cameras import _SightLines
        from forest_fill import MARK, LITTER_MAX_SCALE
        track = route()
        x, y = plan(track)[0].eye[:2]
        twig = dict(asset='/Game/Props/Nature/DeadBranchesqjuwd/SM_DeadBranchesqjuwd01',
                    id=MARK+'litter0-7', x=x, y=y, scale=LITTER_MAX_SCALE)
        self.assertEqual(len(list(_obstacles([twig]))), 1)
        self.assertEqual(len(_SightLines(track, [twig]).props), 0)
        for change in (dict(id='manual'), dict(scale=LITTER_MAX_SCALE+.01),
                       dict(asset='/Game/Foliage/Trees/Pine'), dict(asset='/Game/Props/Fence')):
            with self.subTest(change=change):
                props = _SightLines(track, [twig | change]).props
                self.assertTrue(_scenery(np.array([x, y]), track.points[:1], props)[1])

    def test_crest_between_camera_and_car_sets_minimum_height(self):
        targets = np.array([[0., 0., 1.], [8., 0., 1.]])
        edges = np.array([[[5., -1., 3.], [5., 1., 3.]], [[20., -1., 30.], [20., 1., 30.]]])
        heights = _eye_heights(np.array([10., 0.]), targets, edges)
        self.assertAlmostEqual(heights[0], 5.5)
        self.assertTrue(np.isneginf(heights[1]))

    def test_gantry_has_an_open_lane_and_two_posts(self):
        gate = dict(asset='/Game/Props/Gantries/SM_RallyGantry7m', scale=1, angle=math.pi/2, x=10, y=0)
        props = np.array(list(_obstacles([gate])))
        self.assertEqual(_scenery(np.array([0, 0]), np.array([[20, 0]]), props), (0, False))
        for y in (-4, 4):
            self.assertEqual(_scenery(np.array([0, y]), np.array([[20, y]]), props), (1, False))

    def test_native_component_tracks_and_zooms_at_new_centimetre_stations(self):
        shot = plan(route())[1]
        cuts = np.array(shot.knots) * 100
        data = _component(shot, cuts, [20., 30., 40.], 27, b'focus')
        reader = Reader(data)
        self.assertEqual(reader.header_full(), ([0,1,2,3,16,18,20,30,42,57,61,62,97], []))
        self.assertAlmostEqual(reader.f32(), shot.start * 100)
        self.assertEqual(reader.header(), [0,6,9,11,12])
        self.assertEqual(reader.u8(), 1)
        self.assertGreater(reader.f32(), 0)
        self.assertEqual(struct.unpack('<3d', reader.raw(24)), (0, 0, 80))
        start, end = reader.raw(24), reader.raw(24)
        self.assertNotEqual(start, end)
        lenses = [reader.f32()]
        self.assertEqual(reader.u32(), 4)
        for a, b in zip(cuts, cuts[1:]):
            self.assertEqual(reader.header(), [0,1,2,3,4])
            self.assertAlmostEqual(reader.f32(), a)
            self.assertAlmostEqual(reader.f32(), b)
            self.assertEqual(reader.f32(), lenses[-1])
            lenses.append(reader.f32())
            self.assertEqual(reader.f32(), 1)
        self.assertLess(lenses[2], min(lenses[0], lenses[-1]))
        self.assertEqual(reader.raw(5), b'focus')
        self.assertEqual(reader.f32(), lenses[0])
        self.assertAlmostEqual(reader.f32(), shot.distances[0] * 100, places=3)
        self.assertAlmostEqual(reader.f32(), math.degrees(2 * math.atan(11.88/lenses[0])), places=4)
        self.assertEqual((reader.u8(), reader.i32()), (0, 28))
        self.assertEqual(struct.unpack('<3d', reader.raw(24)), (20, 30, 40))
        self.assertEqual(reader.raw(24), start)
        self.assertEqual(data[reader.p:], b'\x03' + bytes(8))

    def test_unsupported_build_and_unordered_road_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported ACR'):
            apply(b'', None, (), 'other', print)
        track = route()
        track.station[5] = track.station[4]
        with self.assertRaisesRegex(ValueError, 'ordered route'):
            plan(track)


if __name__ == '__main__':
    unittest.main()
