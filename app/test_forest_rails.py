"""Synthetic survey and collision checks. No installed game required."""
import math
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import forest_rails as rails
from project import Ground
import lidar_native as native
from lidar_collision_clear import shape_records


def survey(left=0., right=0., shoulder=0.):
    station = np.arange(0., 701., 2.)
    points = np.column_stack((station, np.zeros_like(station), station*.05))
    ground = [(x, y, .05*x+z) for y, z in
              ((-9., left), (-3., shoulder), (-2., 0.), (2., 0.), (3., shoulder), (9., right))
              for x in (0., 700.)]
    surface = dict(vertices=ground, triangles=[[i, i+1, i+2] if i % 2 == 0 else [i, i+2, i+1]
                                               for i in range(10)])
    lane = dict(vertices=[(x, y, z) for x, _, z in points for y in (-2., 2.)])
    road = dict(centre=points, station=station, surface='asphalt', terrain={'verge': surface},
                road_right=[[0., 1.]]*len(points), driving_mesh=lane, mesh=lane)
    return SimpleNamespace(road=road, points=points, station=station, width=np.full(len(station), 4.),
                           ground=Ground(road), index=cKDTree(points[:, :2]))


class ForestRails(unittest.TestCase):
    def test_fitted_run_needs_sustained_exposure_and_sound_ends(self):
        def spans(drop, outside, valid=True):
            v, d, b = np.broadcast_arrays(valid, drop, outside)
            return [(lo, hi) for lo, hi, score in rails._exposed(v, d, b)]
        # Shallow fall needs an outside bend. A drop hidden behind an
        # unsupported module cannot qualify a neighbouring flat fragment.
        self.assertEqual(spans(np.full(10, 1.8), 0.), [])
        self.assertEqual(spans(np.full(10, 1.8), -24.), [])
        self.assertEqual(spans(np.full(10, 1.8), 24.), [(0, 10)])
        self.assertEqual(spans(np.r_[np.zeros(7), np.full(3, 4.)], 35.), [])
        self.assertEqual(spans(4., 0., np.arange(13) != 6), [])
        self.assertEqual(spans(4., 0., np.arange(17) != 8), [(0, 8), (9, 17)])
        self.assertEqual(spans(2., np.full(5, 18.)), [])
        self.assertEqual(spans(2., np.full(5, 45.)), [(0, 5)])
        # A pair of approach and exit panels fits, except at a sharp
        # inside turn or where the road meets an uphill cut.
        bend = np.r_[-35., 0., np.full(6, 17.), 0., 0.]
        self.assertEqual(spans(np.r_[np.full(9, 2.), -.2], bend), [(1, 9)])

    def test_keep_stronger_site_when_same_side_terminals_are_too_close(self):
        track = survey(-3., -3.)
        def bank(side, a, b, fall):
            return side, a, b, np.array([a, b]), np.full(2, fall)
        zones = [bank(-1, 180., 220., 2.5), bank(-1, 228., 268., 4.),
                 bank(1, 180., 220., 2.5), bank(-1, 300., 340., 2.5)]
        with patch.object(rails, '_banks', return_value=zones):
            result = rails.plan(track)
        self.assertEqual(result['reservations'], [[-1, 227., 269.], [-1, 299., 341.], [1, 179., 221.]])
        self.assertEqual(len(result['boxes']), 30)
        self.assertEqual(len(result['fixtures']), 30)

    def test_mirrored_turns_and_reversed_module_order_keep_the_outside(self):
        track = survey(-2., -2.)
        banks = [(side, 180., 220., np.array([180., 220.]), np.full(2, 1.8)) for side in (-1, 1)]
        def line(_, side, a, b):
            yield np.linspace(a, b, 11)[::-side], np.zeros((11, 3))
        fit = np.ones(10, dtype=bool), np.full(10, .4), np.ones(10), np.zeros((10, 3, 3))
        with patch.object(rails, '_banks', return_value=banks), patch.object(rails, '_pieces', line), \
                patch.object(rails, '_fit', return_value=fit):
            for sign in (-1, 1):
                # Pass through the arctan2 wrap at 180 degrees.
                angle = np.deg2rad(180.+sign*(track.station-200.))
                track.road['road_right'] = np.column_stack((np.cos(angle), np.sin(angle)))
                run, = rails._runs(track)
                self.assertEqual(run.side, -sign)
                self.assertTrue(np.all(sign*np.diff(run.stations) > 0.))

    def test_only_sustained_exposed_banks_and_seated_posts(self):
        for track in (survey(), survey(3., 1.), survey(-4., -4., shoulder=-1.)):
            self.assertEqual(rails.plan(track)['boxes'], [])
        track = survey(-3., 2.)
        track.road['surface'] = 'fine_gravel'
        with self.assertRaisesRegex(ValueError, 'paved'):
            rails.plan(track)

    def test_facing_caps_pitch_and_registration_both_sides(self):
        for side, track in ((-1, survey(-3., 1.)), (1, survey(2., -3.))):
            with self.subTest(side=side):
                plan = rails.plan(track)
                self.assertEqual(plan, rails.plan(track))
                self.assertEqual(len(plan['reservations']), 1)
                bank, start, end = plan['reservations'][0]
                self.assertEqual(bank, side)
                self.assertGreater(start, 120.)
                self.assertLess(end, 700.-220.)
                self.assertGreaterEqual(plan['audit']['minimum_clearance_m'], .32)
                self.assertGreater(plan['audit']['modules'], 10)
                items = plan['fixtures']
                self.assertTrue(items[0]['placement']['asset'].endswith('Begin'))
                self.assertTrue(items[-1]['placement']['asset'].endswith('End'))
                tip = None
                for item, box in zip(items, plan['boxes'], strict=True):
                    pose = np.asarray(item['position'])
                    x, y, z = np.asarray(item['axes'])
                    if tip is not None:
                        np.testing.assert_allclose(pose, tip, atol=1e-8)
                    scale = item['placement']['scale']
                    tip = pose+4*scale*x
                    self.assertAlmostEqual(y[1], -side)
                    self.assertGreater(side*(box[1]-pose[1]), 0.)
                    self.assertAlmostEqual(math.sin(math.radians(box[3])), x[2])
                    self.assertAlmostEqual(box[7], rails.WIDTH*scale)
                    self.assertAlmostEqual(box[8], rails.HEIGHT*scale)
                    np.testing.assert_allclose(np.cross(x, y), z, atol=1e-8)

    def test_terminal_clearance_includes_return_leg(self):
        track = survey()
        a = np.array([[220., 2.7, 0.]])
        b = np.array([[224., 2.7, 0.]])
        self.assertGreater(rails._clearance(track, a, b)[0], .32)
        # The second road crosses the extended tip, beyond the last pivot.
        track.points = np.vstack((track.points, [[700., 5., 0.], [224.5, 5., 0.], [224.5, 3., 0.]]))
        track.index = cKDTree(track.points[:, :2])
        track.width = np.full(len(track.points), 4.)
        self.assertLess(rails._clearance(track, a, b)[0], 0.)

    def test_only_automatic_vegetation_can_be_removed(self):
        from forest_fill import MARK
        plan = rails.plan(survey(-3.))
        x, y, *_ = plan['boxes'][0]
        tree = dict(id=MARK+'canopy', asset='tree', x=x, y=y, angle=0., scale=1., radius=1.)
        grass = dict(tree, id=MARK+'verge')
        other = dict(tree, x=0.)
        rows = [tree, grass, other]
        self.assertEqual(rails.clear(rows, plan), [grass, other])
        self.assertEqual(len(rows), 3)
        # A narrow 8 m fence can reach the rail even with a tiny brush.
        fence = dict(tree, id='hand', asset='fence', y=y-3., radius=.1)
        with patch('native_foliage.mesh_corners', return_value=np.array([[-400, -10, 0], [400, 10, 100]])):
            rails.check_manual([fence], plan)
            with self.assertRaisesRegex(ValueError, 'Move fence'):
                rails.check_manual([dict(fence, angle=math.pi/2)], plan)

    def test_world_fit_translates_boxes_once_and_only_when_requested(self):
        track = survey(-3.)
        boxes = rails.plan(track)['boxes']
        plain, _, origin = native.fit_world(track.road, [])
        road, _, fitted = native.fit_world(dict(track.road, guardrail_boxes=boxes), [])
        self.assertNotIn('guardrail_boxes', plain)
        np.testing.assert_array_equal(origin, fitted)
        source, target = np.asarray(boxes), np.asarray(road['guardrail_boxes'])
        np.testing.assert_allclose(source[:, :3]+origin, target[:, :3])
        np.testing.assert_array_equal(source[:, 3:], target[:, 3:])

    def test_native_shape_dimensions_material_and_activation(self):
        pk = SimpleNamespace(imports=[2 << 62], names=['None'], imported_package_names=lambda: [rails.MATERIAL])
        owner = SimpleNamespace(group=0, soft_pkg=(0, 0), soft_asset=(0, 0), soft_sub=bytes(4))
        rest = struct.pack('<iiii', 0, 1, 0, 0) + native.W._hdr(1) + bytes(12)
        baked = SimpleNamespace(meshes=[owner]*11, mid=bytes(8), rest=rest)
        boxes = rails.plan(survey(-3.))['boxes']
        bounds = np.array([[-1000.]*3, [1000.]*3])
        with self.assertRaisesRegex(ValueError, 'physics world'):
            native._add_guardrails(pk, baked, -1, boxes, bounds/100)
        native._add_guardrails(pk, baked, -1, boxes, bounds)
        native._verify_guardrails(pk, baked, boxes)
        parsed = shape_records(baked.mid)
        np.testing.assert_allclose([p[0] for p in parsed], np.array(boxes)[:, :3])
        np.testing.assert_allclose([p[-1]/100 for p in parsed], np.array(boxes)[:, 6:], atol=1e-6)
        with self.assertRaisesRegex(ValueError, 'collision differs'):
            native._verify_guardrails(pk, baked, boxes[1:])
        baked.rest = rest
        with self.assertRaisesRegex(ValueError, 'registry'):
            native._verify_guardrails(pk, baked, boxes)
