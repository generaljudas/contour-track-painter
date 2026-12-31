"""Check the joint apron and the low cover using synthetic survey geometry."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from desert_stands import SHRUBS, _lit_from_road, _space, hillside, small_shrubs
from greece_soft_fill import _RoadProfiles


class DesertStandTests(TestCase):
    def test_crest_can_hide_a_shadow_unless_the_road_wraps_around_it(self):
        # The first tree has one clear road station off to the side.
        # A ridge masks the second from all stations in its range.
        # The third is on unsurveyed ground, so keep its shadow.
        points = np.array([[98., 102., 0.], [402., 105., 0.], [220., -120., 0.]])
        reach = np.full(len(points), 162.)
        def heights(ground, xy):
            x, y = xy.T
            return np.where((y >= 18.) & (y < 53.) & (x > 54.), 14., np.nan)
        with patch('ground_sampling.sample_heights', heights):
            np.testing.assert_array_equal(_lit_from_road(self.track, points, reach), [True, False, True])
            many = _lit_from_road(self.track, np.tile(points, (350, 1)), np.tile(reach, 350))
        np.testing.assert_array_equal(many, np.tile([True, False, True], 350))

    def setUp(self):
        s = np.arange(501.)
        points = np.column_stack([s, s*0., s*0.])
        self.track = SimpleNamespace(ground=None, info={}, station=s, points=points,
                                     index=cKDTree(points[:, :2]), width=s*0.+5.,
                                     road=dict(road_right=np.tile([0., 1.], (len(s), 1))))

    def test_joint_spacing_keeps_the_author_and_thins_the_generated_apron(self):
        def plant(label, x, y, asset=SHRUBS[0]):
            return dict(id=label, asset=asset, x=x, y=y, scale=1.)

        hand = plant('hand', 112., 85.)
        grass = plant('grass', 112., 85., 'grass')
        edit = plant('apron', 112., 85.)
        near = plant('near', 114., 10.)
        source = [edit, grass, near]
        generated, band = hillside(self.track, source, [hand])
        self.assertEqual([grass, near], band)
        self.assertEqual([edit, grass, near], source)
        self.assertEqual((generated, band), hillside(self.track, source, [hand]))
        self.assertEqual(len(generated), len({r['id'] for r in generated}))
        xy = np.array([[p['x'], p['y']] for p in generated])
        self.assertGreater(np.min(np.linalg.norm(xy-[112., 85.], axis=1)), 2.)
        distance = self.track.index.query(xy)[0]
        self.assertTrue(((distance >= 20.) & (distance < 450.)).all())
        self.assertGreater(xy[:, 1].max(), 375.)
        self.assertLess(xy[:, 1].min(), -375.)
        neighbour = cKDTree(xy).query(xy, k=2)[0][:, 1]
        inner = (distance > 75.) & (distance < 135.)
        far = (distance > 190.) & (distance < 320.)
        self.assertTrue(4.8 < np.median(neighbour[inner]) < 7.0)
        self.assertGreater(np.median(neighbour[far]), np.median(neighbour[inner])+1.)
        self.assertEqual(hillside(self.track, [], [])[1], [])

    def test_spacing_uses_priority_and_local_crowns(self):
        xy = np.array([[0., 1.], [0., 2.], [0., 4.5], [0., 9.5]])
        take = _space(xy, np.array([1., 2., 4., 4.]), np.array([.6, .84, .75, .6]))
        np.testing.assert_array_equal(take, [False, True, False, True])

    def test_broad_crowns_can_share_the_verge_without_overhang(self):
        road = _RoadProfiles(self.track, measure=False)
        road.cover_turn = np.zeros_like(road.station)
        names = SHRUBS+['/Game/Foliage/Trees/Boxthorn/SM_Boxthorn04']
        radii = np.array([4.36, 2.1, 2.94, .2])

        def level(ground, xy, grades):
            grades[:] = 0.
            return grades

        with patch('ground_sampling.sample_heights', level):
            output = small_shrubs(road, names, radii, np.zeros((0, 10)), [], 'test-')
        verge = [p for p in output if abs(p['y']) < 2.5+5.]
        broad = [p for p in verge if p['asset'] == SHRUBS[0]]
        self.assertGreater(len(broad), len(verge)*.2)
        self.assertLess(len(broad), len(verge)*.6)
        for p in broad:
            self.assertGreater(abs(p['y'])-2.5-radii[0]*p['scale'], 1.2)
            self.assertTrue(.37 <= p['scale'] <= .64)

    def test_low_scrub_protects_apex_clearance_and_hand_placements(self):
        road = _RoadProfiles(self.track, measure=False)
        road.cover_turn = np.full(len(road.station), 23.)
        names = SHRUBS+['/Game/Foliage/Trees/Boxthorn/SM_Boxthorn04']
        radii = np.array([4.36, 2.1, 2.94, .2])
        points = np.zeros((1, 10))
        points[0, :4] = [250., -6., 0., 1.]
        args = road, names, radii, points, [[175., -6.]], 'test-'

        def surface(ground, xy, grades):
            grades[:] = np.where(xy[:, 0] > 300., .81, .18)
            return grades*xy[:, 1]

        with patch('ground_sampling.sample_heights', surface):
            output = small_shrubs(*args)
            self.assertEqual(output, small_shrubs(*args))
            self.assertFalse(small_shrubs(road, [], [], [], [], 'test-'))
        self.assertGreater(len(output), 12)
        for p in output:
            radius = radii[names.index(p['asset'])]*p['scale']
            self.assertLess(p['y'], -2.5-1.2-radius)
            self.assertLessEqual(p['x'], 300.)
            self.assertGreater(np.hypot(p['x']-175., p['y']+6.), .95+radius)
            self.assertGreater(np.hypot(p['x']-250., p['y']+6.), 2.)
